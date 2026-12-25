"""Discover call sites, link the fixed modules and apply a bounded bulk migration."""
import argparse
from copy import deepcopy
from pathlib import Path
import re
import subprocess
import time

from fixture import ROOT, VARIABLES, csharp_line, module, policy_fn, read, sha, write
from air_context import dependencies
import air_edit
from air_policy import digest

HEADER = "namespace AIRSharp.Generated;\npublic static class AirExports\n{\n"
MAX_INDEX = 256_000
SOURCE_FUNCTION = re.compile(r"^    public static int (\w+)\(([^\n]*)\) => ([^\n]+);$", re.M)


def source_text(base,mode,kind,id_):
    p = module(base,mode,kind,id_)
    return read(p) if mode == "air" else p.read_text(encoding="utf8")


def build_index(base):
    start=time.perf_counter()
    catalog = base/"source"/"air"
    policies = {}
    label_keys = {}
    for file in sorted((catalog/"policies").glob("*.json")):
        policy=read(file)
        if policy["label"] in label_keys or policy["function"]["id"]!=file.stem:
            raise ValueError("Duplicate label or mismatched policy function")
        label_keys[policy["label"]]=file.stem
        policies[file.stem]=[]
    reports={}
    for file in sorted((catalog/"reports").glob("*.json")):
        item=read(file)
        if dependencies(item["function"]["body"])!=["quote_final"] or item["consumer"] in reports:
            raise ValueError("Invalid report dependency")
        reports[item["consumer"]]=file.stem
    for file in sorted((catalog/"consumers").glob("*.json")):
        called=dependencies(read(file)["function"]["body"])
        if len(called)!=1 or file.stem not in reports or called[0] not in policies:
            raise ValueError("Invalid consumer dependency")
        policies[called[0]].append(file.stem)
    index=dict(version=1,labels=label_keys,policies=policies,reports=reports,
               sourceHashes={f.relative_to(catalog).as_posix():sha(f) for f in sorted(catalog.rglob("*.json"))})
    write(base/"index.json",index)
    return dict(seconds=time.perf_counter()-start,size=(base/"index.json").stat().st_size)


def query_index(base,label,approved_hash):
    path=base/"index.json"
    if path.stat().st_size>MAX_INDEX or sha(path)!=approved_hash:
        raise ValueError("Unapproved dependency index")
    doc=read(path)
    if doc["version"]!=1 or label not in doc["labels"]:
        raise ValueError("Unknown policy label")
    key=doc["labels"][label]
    return key,doc["policies"][key],doc["reports"],doc["sourceHashes"]


def search(base,mode,label,rg):
    catalog=base/"source"/mode
    calls=[]
    def match(tree,value):
        cmd=[rg,"-l","-F","--",value,str(catalog/tree)]
        result=subprocess.run(cmd,capture_output=True,timeout=10,check=True)
        calls.append(dict(command=cmd,stdoutBytes=len(result.stdout)))
        return sorted(Path(line).stem for line in result.stdout.decode().splitlines())
    match_text=f"// Desk policy label {label}" if mode=="cs" else f'"label": "{label}"'
    roots=match("policies",match_text)
    if len(roots)!=1:
        raise ValueError("Label must select exactly one policy")
    key=roots[0]
    ref=key.title()+"(" if mode=="cs" else f'"function": "{key}"'
    callers=match("consumers",ref)
    report_names=match("reports","// Consumer " if mode=="cs" else '"consumer": "')
    if not set(callers)<=set(report_names):
        raise ValueError("Missing report dependency")
    return key,callers,{f:f for f in report_names},calls


def lookup(base,mode,request,label,approved_hash,rg):
    start=time.perf_counter()
    if type(request) is not dict or set(request)!={"find","detail"}:
        raise ValueError("Expected find and detail")
    if request["find"]!=label or request["detail"] not in ("summary","list"):
        raise ValueError("Specify the exact policy label and a supported detail")
    language="cs" if mode=="cs" else "air"
    search_start=time.perf_counter()
    if mode=="index":
        key,callers,reports,hashes=query_index(base,label,approved_hash)
        search_calls=[]
    else:
        key,callers,reports,search_calls=search(base,language,label,rg)
        hashes=None
    lookup_seconds=time.perf_counter()-search_start
    files=[("policies",key),("consumers",callers[0]),("reports",reports[callers[0]])]
    policy,example,report = [source_text(base,language,kind,name) for kind,name in files]
    paths=[module(base,language,kind,name) for kind,name in files]
    if hashes is not None:
        for path in paths:
            rel=path.relative_to(base/"source"/"air").as_posix()
            if sha(path)!=hashes.get(rel):
                raise ValueError("Stale indexed source")
    from corpus import render
    provider=policy.strip() if language=="cs" else render(policy["function"]["body"])
    old_call=example.strip() if language=="cs" else render(example["function"]["body"])
    after=report.strip() if language=="cs" else render(report["function"]["body"])
    view=dict(label=label,policy=key,providerSource=provider,consumerSource=old_call,reportSource=after,
              directCount=len(callers),indirectCount=len(callers),first=callers[0])
    if request["detail"]=="list":
        view["direct"]=callers
        view["indirect"]=[reports[id_] for id_ in callers]
    bytes_read=sum(p.stat().st_size for p in paths)
    return view,callers,dict(seconds=time.perf_counter()-start,lookupSeconds=lookup_seconds,
       reads=[p.relative_to(base).as_posix() for p in paths],fileBytes=bytes_read,commands=search_calls,
       indexBytes=(base/"index.json").stat().st_size if mode=="index" else 0)


def apply(base,mode,key,id_,body,forward,stage):
    lang="cs" if mode=="cs" else "air"
    provider=source_text(base,lang,"policies",key)
    consumer=source_text(base,lang,"consumers",id_)
    report=source_text(base,lang,"reports",id_)
    if lang=="cs":
        if body is not None:
            ref=key.title()
            incoming=SOURCE_FUNCTION.search(consumer)
            if not incoming or re.findall(r"\b([A-Za-z]+)\(",incoming[3])!=[ref,"checked"]:
                raise ValueError("Expected one exact caller in its approved fragment")
            before=incoming[3]
            # Match the terminal argument in the existing approved two-argument fragment.
            if not before.endswith(", digit)"):
                raise ValueError("Caller is not a compatible two-argument site")
            rewritten=before[:-1]+", "+", ".join(forward)+")"
            consumer=consumer[:incoming.start(3)]+rewritten+consumer[incoming.end(3):]
            provider=f"    public static int {ref}(int tens, int digit, bool cash, bool issued) => {body};\n"
        out=stage/"candidate.cs"
        out.parent.mkdir(parents=True,exist_ok=True)
        out.write_text(HEADER+provider+consumer+report+"}\n",encoding="utf8",newline="\n")
        return out
    fn=consumer["function"]
    doc=dict(schemaVersion="0.1",moduleId=id_,functions=[fn,report["function"],provider["function"]])
    if body is not None:
        from air_policy import json_bytes
        from corpus import signature
        from fixture import function
        matches=[node for _,node in air_edit.walk(fn["body"]) if node.get("function")==key]
        if len(matches)!=1 or len(matches[0]["args"])!=2:
            raise ValueError("Caller is not a compatible two-argument site")
        old=matches[0]
        replacement=deepcopy(old)
        for pos,arg in enumerate(forward,1):
            node=dict(id=f"forward_{pos}",op="arg",parameter=arg) if arg in VARIABLES else dict(
                id=f"forward_{pos}",op="const",type="bool",value=arg=="true")
            replacement["args"].append(node)
        if mode=="index":
            raw,contract=json_bytes(doc),json_bytes(signature(doc))
            op=dict(op="ReplaceExpression",function=fn["id"],node=old["id"])
            approval=air_edit.authorize(raw,contract,[op])
            proposed=dict(operations=[dict(**op,expression=replacement)])
            doc,_=air_edit.transform(raw,contract,proposed,approval)
            write(stage/"approved-edit.json",dict(approval=approval,proposal=proposed))
        else:
            old.update(replacement)
        doc["functions"][-1]=function(key,key.title(),VARIABLES,body,{})
    out=stage/"candidate.air.json"
    write(out,doc)
    return out


def validate_response(value,mode):
    if type(value) is not dict or set(value)!={"implementation","forward","select"}:
        raise ValueError("Response must provide implementation, forward and select")
    expr,forward,selection=(value[k] for k in ("implementation","forward","select"))
    if type(expr) is not str or not 1<=len(expr)<=2500:
        raise ValueError("Implementation must be a bounded expression")
    if mode=="cs":
        if (not re.fullmatch(r"[a-zA-Z0-9_ ()+*<>=!?:,&|\-]+",expr) or
                set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*",expr))-
                {*VARIABLES,"checked","true","false"}):
            raise ValueError("Unsupported C# expression")
    if type(forward) is not list or len(forward)!=2 or any(
            not isinstance(arg,str) or arg not in ("cash","issued","true","false") for arg in forward):
        raise ValueError("Expected two approved boolean operands")
    if selection!="callers" and (type(selection) is not list or not selection or len(selection)>120 or
           any(type(f) is not str or not re.fullmatch(r"q_[a-f0-9]{7}",f) for f in selection) or
           len(set(selection))!=len(selection)):
        raise ValueError("Select callers or distinct module IDs")
    return expr,forward,selection


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base",type=Path)
    parser.add_argument("command",choices=("index","query"))
    parser.add_argument("--label")
    parser.add_argument("--approved-sha256")
    parser.add_argument("--list",action="store_true")
    args=parser.parse_args()
    if args.command=="index":
        if (args.base/"index.json").exists():
            parser.error("Index already exists.")
        print(build_index(args.base),sha(args.base/"index.json"))
    else:
        import json
        context,_,_=lookup(args.base,"index",dict(find=args.label,detail="list" if args.list else "summary"),
                           args.label,args.approved_sha256,None)
        print(json.dumps(context,ensure_ascii=False))
