"""Apply a separately authorized transaction to an AIR document and emit a new bundle."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import tempfile
import zipfile

from air_policy import (DEFAULT_AIR, ROOT, PolicyError, checked_read, digest, json_bytes,
                        parse_json, publish, read_limited, require_keys, scalar, validate_document)

NODE_OPS = {"SetConstant", "ReplaceExpression", "ReplaceCondition", "InsertBranch"}
VALUE_FIELDS = {
    "SetConstant": ("value",),
    "ReplaceExpression": ("expression",),
    "ReplaceCondition": ("condition",),
    "InsertBranch": ("id", "condition", "then"),
    "ReplaceFunction": ("body",),
    "AddDependency": (),
    "UpdateContract": ("contractSha256",),
}
CHILD_SLOTS = {
    **{name: ("left", "right") for name in ("add", "sub", "mul", "eq", "lt", "le")},
    "if": ("condition", "then", "else"),
}


def error(code, message):
    raise PolicyError(code, message)


def structure_sha(value):
    return digest(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf8"))


def child_paths(node):
    op = node["op"]
    if op in ("call", "call_external"):
        return [("args", i) for i in range(len(node["args"]))]
    return [(key,) for key in CHILD_SLOTS.get(op, ())]


def walk(node, path=()):
    yield path, node
    for child in child_paths(node):
        yield from walk(get(node, child), path+child)


def get(root, path):
    for key in path:
        root = root[key]
    return root


def put(root, path, value):
    get(root, path[:-1])[path[-1]] = value


def unique(items, key, label):
    matches=[index for index,item in enumerate(items) if item[key[0]] == key[1]]
    if len(matches)!=1:
        error("EDIT2002",f"Expected one {label}.")
    return matches[0]


def scope(operation):
    op=operation.get("op")
    if op in NODE_OPS:
        return ("op","function","node")
    if op=="ReplaceFunction":
        return ("op","function")
    if op=="AddDependency":
        return ("op","reference")
    if op=="UpdateContract":
        return ("op",)
    error("EDIT1001","Unknown edit operation.")


def locate(doc, selector):
    op=selector["op"]
    if op in ("AddDependency","UpdateContract"):
        return None
    index=unique(doc["functions"],("id",selector["function"]),"approved target function")
    prefix=("functions",index)
    if op=="ReplaceFunction":
        return prefix
    body=doc["functions"][index]["body"]
    matches=[p for p,node in walk(body) if node["id"]==selector["node"]]
    if len(matches)!=1:
        error("EDIT2002","Expected one approved expression target.")
    return prefix+("body",)+matches[0]


def snapshot(doc, contract, operation, path):
    if operation["op"]=="AddDependency":
        return dict(schemaVersion=doc["schemaVersion"],references=doc.get("references",[]))
    if operation["op"]=="UpdateContract":
        return contract
    return get(doc,path)


def authorize(source, contract, selectors, *, external_sha=None, next_sha=None):
    doc=parse_json(source)
    sig=parse_json(contract)
    grants=[]
    for sel in selectors:
        require_keys(sel,scope(sel))
        target=locate(doc,sel)
        grants.append(dict(**sel,targetSha256=structure_sha(snapshot(doc,sig,sel,target))))
    return dict(version=1,sourceSha256=digest(source),contractSha256=digest(contract),grants=grants,
                externalSha256=external_sha,nextContractSha256=next_sha)


def result_type(node, fn, doc, external):
    op=node["op"]
    if op=="const":
        return node["type"]
    if op=="arg":
        index=unique(fn["parameters"],("id",node["parameter"]),"parameter")
        return fn["parameters"][index]["type"]
    if op in ("add","sub","mul"):
        return "i32"
    if op in ("eq","lt","le"):
        return "bool"
    if op=="if":
        return result_type(node["then"],fn,doc,external)
    if op=="call":
        index=unique(doc["functions"],("id",node["function"]),"call target")
        return doc["functions"][index]["returns"]
    if op=="call_external":
        apis=[item for item in external.get("apis",[]) if item["reference"]==node["reference"] and item["api"]==node["api"]]
        if len(apis)==1:
            return apis[0]["returns"]
    error("EDIT2003","Unable to resolve the expression type.")


def patch_node(doc, path, operation, external):
    op=operation["op"]
    old=get(doc,path)
    fn=doc["functions"][path[1]]
    if op=="ReplaceFunction":
        after=operation["body"]
        if result_type(after,fn,doc,external)!=fn["returns"]:
            error("EDIT2003","Replacement function body has a different type.")
        put(doc,path+("body",),after)
        return
    if op=="SetConstant":
        value=operation["value"]
        if old["op"]!="const" or not scalar(value) or type(value) is not type(old["value"]):
            error("EDIT2003","SetConstant requires the original scalar type.")
        old["value"]=value
        return
    if op=="ReplaceCondition":
        condition=operation["condition"]
        if old["op"]!="if" or result_type(condition,fn,doc,external)!="bool":
            error("EDIT2003","ReplaceCondition requires an if expression and a bool predicate.")
        if condition["id"]!=old["condition"]["id"]:
            error("EDIT2002","The predicate root ID must be preserved.")
        old["condition"]=condition
        return
    if op=="ReplaceExpression":
        after=operation["expression"]
        if after["id"]!=old["id"]:
            error("EDIT2002","The expression root ID must be preserved.")
    else:
        condition, then=operation["condition"],operation["then"]
        if result_type(condition,fn,doc,external)!="bool":
            error("EDIT2003","InsertBranch requires a bool predicate.")
        if result_type(then,fn,doc,external)!=result_type(old,fn,doc,external):
            error("EDIT2003","The inserted arm has a different type.")
        after=dict(id=operation["id"],op="if",condition=condition,then=then,**{"else":old})
    if result_type(after,fn,doc,external)!=result_type(old,fn,doc,external):
        error("EDIT2003","The replacement changes the expression type.")
    put(doc,path,after)


def contract_transition(old, next_):
    require_keys(next_,("schemaVersion","moduleId","functions"))
    if next_["moduleId"]!=old["moduleId"] or next_["schemaVersion"]!=old["schemaVersion"]:
        error("EDIT2004","The next contract changes the module or version.")
    before,after=old["functions"],next_["functions"]
    if len(before)!=len(after):
        error("EDIT2004","The next contract changes the public function set.")
    for original,replacement in zip(before,after,strict=True):
        exclude=lambda row:{k:v for k,v in row.items() if k!="allowedFailures"}
        if exclude(original)!=exclude(replacement) or not set(replacement["allowedFailures"])<=set(original["allowedFailures"]):
            error("EDIT2004","The next contract changes the public ABI, effects or widens allowed failures.")


def transform(source, contract, proposal, approval, *, external_bytes=None, next_bytes=None):
    """Return a separate AIR value and approved contract bytes. No disk writes."""
    require_keys(approval,("version","sourceSha256","contractSha256","grants","externalSha256","nextContractSha256"))
    if type(approval["version"]) is not int or approval["version"]!=1:
        error("EDIT1001","Unsupported approval version.")
    if digest(source)!=approval["sourceSha256"] or digest(contract)!=approval["contractSha256"]:
        error("EDIT2001","Approval is stale for the source or contract.")
    if (digest(external_bytes) if external_bytes else None)!=approval["externalSha256"]:
        error("EDIT2004","The trusted external manifest does not match.")
    if (digest(next_bytes) if next_bytes else None)!=approval["nextContractSha256"]:
        error("EDIT2004","The trusted replacement contract does not match.")
    doc,sig=parse_json(source),parse_json(contract)
    external=parse_json(external_bytes) if external_bytes else {}
    require_keys(proposal,("operations",))
    operations,grants=proposal["operations"],approval["grants"]
    if not isinstance(operations,list) or not isinstance(grants,list) or not 1<=len(operations)==len(grants)<=32:
        error("EDIT1001","Expected matching bounded operation and grant lists.")
    resolved=[]
    seen=[]
    for operation,grant in zip(operations,grants,strict=True):
        fields=scope(operation)
        op=operation["op"]
        require_keys(operation,(*fields,*VALUE_FIELDS[op]))
        require_keys(grant,(*fields,"targetSha256"))
        if {k:operation[k] for k in fields}!={k:grant[k] for k in fields}:
            error("EDIT2001","Operation target does not match the grant.")
        path=locate(doc,operation)
        if structure_sha(snapshot(doc,sig,operation,path))!=grant["targetSha256"]:
            error("EDIT2001","The approved target has changed.")
        if path is not None:
            for prior in (p for _,p in resolved if p is not None):
                length=min(len(prior),len(path))
                if prior[:length]==path[:length]:
                    error("EDIT2005","Overlapping expression or function edits.")
        elif op in seen:
            error("EDIT2005","Overlapping module or contract edits.")
        seen.append(op)
        resolved.append((operation,path))

    for operation,path in resolved:
        if operation["op"]=="AddDependency":
            ref=operation["reference"]
            approved={api["reference"] for api in external.get("apis",[])}
            current=doc.get("references",[])
            if ref not in approved or ref in current:
                error("EDIT2004","Dependency must be new and already granted by the external approval.")
            doc["schemaVersion"]="0.2"
            doc["references"]=[*current,ref]
        elif operation["op"]=="UpdateContract":
            if not next_bytes or operation["contractSha256"]!=digest(next_bytes):
                error("EDIT2004","The requested next contract is not independently approved.")
            contract_transition(sig,parse_json(next_bytes))
            contract=next_bytes
        else:
            patch_node(doc,path,operation,external)
    return doc,contract


def gate(air, candidate, contract, cases, dest, external=None, assets=None):
    if external and not (assets and cases):
        error("EDIT3001","External candidates require the pre-approved assets and isolation corpus.")
    if not cases:
        return validate_document(parse_json(candidate.read_bytes()),contract,digest(contract.read_bytes()),air)

    verb="conformance-external" if external else "conformance-wasm"
    command=[air,verb,candidate,"--contract",contract,"--approved-sha256",digest(contract.read_bytes()),
        "--cases",cases,"--approved-cases-sha256",digest(cases.read_bytes()),"--out",dest,"--json"]
    if external:
        command.extend(["--external-contract",external,"--approved-external-sha256",digest(external.read_bytes()),"--assets",assets])
    run=subprocess.run([str(v) for v in command],cwd=ROOT,capture_output=True,encoding="utf8",errors="replace",timeout=180)
    if run.returncode:
        try:
            diagnostic=json.loads(run.stdout).get("diagnostics",[{}])[0]
        except (ValueError,IndexError):
            diagnostic={}
        error(str(diagnostic.get("code","EDIT3001")),str(diagnostic.get("message","AIR conformance failed."))[:220])
    return json.loads((dest/"conformance.json").read_bytes())


def edit_bundle(args):
    entries=[(args.source,None),(args.contract,args.contract_sha256),(args.approval,args.approval_sha256),
             (args.proposal,None),(args.external,args.external_sha256),(args.next_contract,args.next_contract_sha256),
             (args.cases,args.cases_sha256)]
    reads={}
    for path,expected in entries:
        if path is not None:
            reads[path]=read_limited(path) if path in (args.source,args.proposal) else checked_read(path,expected)
    before=reads[args.source]
    old_contract=reads[args.contract]
    if parse_json(before)["schemaVersion"]=="0.1":
        validate_document(parse_json(before),args.contract,digest(old_contract),args.air)
    doc,contract=transform(before,old_contract,parse_json(reads[args.proposal]),parse_json(reads[args.approval]),
        external_bytes=reads.get(args.external),next_bytes=reads.get(args.next_contract))
    if (doc["schemaVersion"]=="0.2")!=bool(args.external):
        error("EDIT3001","AIR 0.2 requires the separately pinned external gate.")
    if args.output.exists():
        error("EDIT2006","Output already exists.")
    with tempfile.TemporaryDirectory(prefix=".air-edit-",dir=args.output.parent) as name:
        work=Path(name)
        src,approved=work/"candidate.air.json",work/"candidate.contract.json"
        src.write_bytes(json_bytes(doc))
        approved.write_bytes(contract)
        copies={}
        for label,path in (("cases",args.cases),("external",args.external)):
            if path:
                copies[label]=work/f"{label}.json"
                copies[label].write_bytes(reads[path])
        result=gate(args.air,src,approved,copies.get("cases"),work/"conformance",copies.get("external"),args.assets)
        for path,data in reads.items():
            if read_limited(path)!=data:
                error("EDIT2001","An input changed before publication.")
        receipt=dict(status="ok",sourceSha256=digest(before),candidateSha256=digest(src.read_bytes()),
            contractSha256=digest(contract),approvalSha256=digest(reads[args.approval]),
            proposalSha256=digest(reads[args.proposal]),casesSha256=args.cases_sha256,
            acceptance="pass" if args.cases else "not-run")
        archive=work/"result.zip"
        with zipfile.ZipFile(archive,"w",compression=zipfile.ZIP_DEFLATED) as bundle:
            bundle.write(src,"candidate.air.json")
            bundle.write(approved,"candidate.contract.json")
            bundle.writestr("receipt.json",json_bytes(receipt))
            bundle.writestr("validation.json",json_bytes(result))
        publish(args.output,archive.read_bytes())
    return receipt


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    for field in ("approval","proposal","contract","output"):
        parser.add_argument("--"+field,type=Path,required=True)
    for field in ("external","assets","next-contract","cases"):
        parser.add_argument("--"+field,type=Path)
    for field in ("approval","contract","external","next-contract","cases"):
        parser.add_argument("--"+field+"-sha256",required=field in ("approval","contract"))
    parser.add_argument("--air",type=Path,default=DEFAULT_AIR)
    args=parser.parse_args()
    for key,value in vars(args).items():
        if isinstance(value,Path):
            setattr(args,key,value.resolve())
    try:
        print(json.dumps(edit_bundle(args),ensure_ascii=False))
        return 0
    except (PolicyError,OSError,ValueError,KeyError,TypeError,RecursionError,subprocess.TimeoutExpired) as exc:
        print(json.dumps(dict(status="error",code=getattr(exc,"code","EDIT1001"),message=str(exc)[:240])))
        return 2


if __name__=="__main__":
    raise SystemExit(main())
