"""Exercise actual bundle publication, contract narrowing and the existing 003 external gate."""
import argparse
from copy import deepcopy
from pathlib import Path
import json
import shutil
import subprocess
import sys
import time
import zipfile

from prepare import ROOT, BASE, CONTRACT, save, read, digest
from air_edit import authorize, scope

EDITOR=ROOT/"scripts/air_edit.py"
EXTERNAL_FIX=ROOT/"specs/003-air-external-references/fixtures"
EXTERNAL_ORIGIN=ROOT/"artifacts/normalization-007-verified/external"


def sha(path):
    return digest(path.read_bytes())


def invoke(base, label, source, contract, ops, *, expected="ok", external=None, assets=None, next_=None,
           cases=None, previous_approval=None, output=None):
    folder=base/label
    folder.mkdir()
    auth=folder/"approval.json"
    proposal=folder/"proposal.json"
    if previous_approval:
        shutil.copyfile(previous_approval,auth)
    else:
        save(auth,authorize(source.read_bytes(),contract.read_bytes(),[{k:op[k] for k in scope(op)} for op in ops],
            external_sha=sha(external) if external else None,next_sha=sha(next_) if next_ else None))
    save(proposal,{"operations":ops})
    dest=output or folder/"result.zip"
    snap={p:sha(p) for p in (source,contract,auth,proposal) if p.exists()}
    occupied=dest.read_bytes() if dest.exists() else None
    command=[sys.executable,"-B",EDITOR,source,"--contract",contract,"--contract-sha256",sha(contract),
             "--approval",auth,"--approval-sha256",sha(auth),"--proposal",proposal,"--output",dest]
    for key,val in (("external",external),("next-contract",next_),("cases",cases)):
        if val:
            command.extend(["--"+key,val,"--"+key+"-sha256",sha(val)])
    if assets:
        command.extend(["--assets",assets])
    start=time.perf_counter()
    run=subprocess.run([str(v) for v in command],cwd=ROOT,capture_output=True,encoding="utf8",timeout=180)
    result=json.loads(run.stdout)
    assert all(sha(path)==value for path,value in snap.items()),"An input changed"
    assert result.get("code",result["status"])==expected,(label,result,run.stderr)
    proof=dict(id=label,exit=run.returncode,status=result,seconds=time.perf_counter()-start)
    if expected=="ok":
        assert run.returncode==0 and dest.exists()
        with zipfile.ZipFile(dest) as bundle:
            proof["receipt"]=json.loads(bundle.read("receipt.json"))
            validation=json.loads(bundle.read("validation.json"))
            cases_=validation.get("cases",[])
            proof["cases"]=len(cases_)
            if cases_:
                assert all(row.get("expected")==row.get("reference") and row.get("expected")==row.get("cil")
                           for row in cases_), validation
    else:
        assert run.returncode!=0 and (not dest.exists() if occupied is None else dest.read_bytes()==occupied)
    save(folder/"result.json",proof)
    return proof


def main(base,study):
    base.mkdir(parents=True)
    all_checks=[]
    stage1=read(study/"stage-1/proposal.json")["operations"][0]
    wrong=deepcopy(stage1)
    wrong["value"]=True
    all_checks.append(invoke(base,"wrong-type",BASE,CONTRACT,[wrong],expected="EDIT2003"))
    all_checks.append(invoke(base,"same-node-conflict",BASE,CONTRACT,[stage1,stage1],expected="EDIT2005"))
    doc=read(BASE)
    rate=next(fn for fn in doc["functions"] if fn["id"]=="rate")
    whole=dict(op="ReplaceFunction",function="rate",body=rate["body"])
    all_checks.append(invoke(base,"ancestor-conflict",BASE,CONTRACT,[whole,stage1],expected="EDIT2005"))
    initial=study/"stage-1/authorization.json"
    wrong_target=dict(stage1,node=rate["body"]["else"]["then"]["id"])
    all_checks.append(invoke(base,"unapproved-target",BASE,CONTRACT,[wrong_target],previous_approval=initial,expected="EDIT2001"))
    stale=base/"stale.air.json"
    stale.write_bytes(BASE.read_bytes()+b" ")
    all_checks.append(invoke(base,"stale-source",stale,CONTRACT,[stage1],previous_approval=initial,expected="EDIT2001"))
    bad_auth=base/"target-mismatch.json"
    permission=read(initial)
    permission["grants"][0]["targetSha256"]="0"*64
    save(bad_auth,permission)
    all_checks.append(invoke(base,"stale-target",BASE,CONTRACT,[stage1],previous_approval=bad_auth,expected="EDIT2001"))
    broken=read(study/"stage-1/function-cases.json")
    broken[-1]["expected"]={"value":123456}
    bad_cases=base/"bad-cases.json"
    save(bad_cases,broken)
    canonical=base/"recovery.zip"
    all_checks.append(invoke(base,"failed-gate",BASE,CONTRACT,[stage1],cases=bad_cases,output=canonical,expected="AIR5001"))
    all_checks.append(invoke(base,"recover-with-approved-oracle",BASE,CONTRACT,[stage1],
        cases=study/"stage-1/function-cases.json",output=canonical))
    all_checks.append(invoke(base,"no-overwrite",BASE,CONTRACT,[stage1],output=canonical,expected="EDIT2006"))

    shipping=next(fn for fn in doc["functions"] if fn["id"]=="shipping")
    old=shipping["body"]["else"]
    replacement=dict(id=old["id"],op="if",condition=dict(id="check_true",op="const",type="bool",value=True),
                     then=dict(id="check_zero_a",op="const",type="i32",value=0),
                     **{"else":dict(id="check_zero_b",op="const",type="i32",value=0)})
    direct=dict(op="ReplaceExpression",function="shipping",node=old["id"],expression=replacement)
    original_cases=base/"legacy-shipping.cases.json"
    save(original_cases,[dict(caseId="fee",function="shipping",arguments=[99999],expected={"value":3000}),
                         dict(caseId="free",function="shipping",arguments=[100000],expected={"value":0})])
    all_checks.append(invoke(base,"replace-expression",BASE,CONTRACT,[direct],cases=original_cases))

    broad=base/"broader.contract.json"
    old_contract=read(CONTRACT)
    next(f for f in old_contract["functions"] if f["id"]=="rate")["allowedFailures"]=["overflow"]
    save(broad,old_contract)
    all_checks.append(invoke(base,"update-contract",BASE,broad,[dict(op="UpdateContract",contractSha256=sha(CONTRACT))],next_=CONTRACT))
    all_checks.append(invoke(base,"rejected-contract-expansion",BASE,CONTRACT,[dict(op="UpdateContract",contractSha256=sha(broad))],
                             next_=broad,expected="EDIT2004"))

    with zipfile.ZipFile(base/"update-contract/result.zip") as bundle:
        assert bundle.read("candidate.contract.json")==CONTRACT.read_bytes()
    different=base/"abi-change.contract.json"
    edited=read(CONTRACT)
    edited["functions"][0]["name"]="Different"
    save(different,edited)
    all_checks.append(invoke(base,"rejected-contract-abi-change",BASE,CONTRACT,
        [dict(op="UpdateContract",contractSha256=sha(different))],next_=different,expected="EDIT2004"))

    target=read(EXTERNAL_FIX/"fee.air.json")
    before=deepcopy(target)
    before["schemaVersion"]="0.1"
    before.pop("references")
    calls=[dict(op="AddDependency",reference="billing")]
    for initial,result in zip(before["functions"],target["functions"],strict=True):
        root_id=initial["body"]["id"]
        initial["body"]=dict(id=root_id,op="const",type="bool",value=False) if initial["returns"]=="bool" else dict(
            id=root_id,op="arg",parameter=initial["parameters"][0]["id"])
        calls.append(dict(op="ReplaceExpression",function=initial["id"],node=root_id,expression=result["body"]))
    origin=base/"before-external.air.json"
    save(origin,before)
    approval=EXTERNAL_ORIGIN/"dll.approval.json"
    assets=EXTERNAL_ORIGIN/"dll-input"
    spec=EXTERNAL_FIX/"fee.contract.json"
    corpus=EXTERNAL_FIX/"fee.cases.json"
    all_checks.append(invoke(base,"unapproved-dependency",origin,spec,[dict(op="AddDependency",reference="other")],
        external=approval,assets=assets,cases=corpus,expected="EDIT2004"))
    all_checks.append(invoke(base,"registered-external-call",origin,spec,calls,external=approval,assets=assets,cases=corpus))
    all_checks.append(invoke(base,"registered-nuget-external-call",origin,spec,calls,
        external=EXTERNAL_ORIGIN/"nuget.approval.json",assets=EXTERNAL_ORIGIN/"nuget-input",cases=corpus))
    tampered=base/"tampered-assets"
    shutil.copytree(assets,tampered)
    file=tampered/"Company.Billing.Fees.dll"
    file.write_bytes(file.read_bytes()+b"changed")
    all_checks.append(invoke(base,"tampered-asset",origin,spec,calls,external=approval,assets=tampered,cases=corpus,expected="AIR3001"))
    save(base/"summary.json",all_checks)
    print(len(all_checks),"transaction checks passed",flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    p.add_argument("study",type=Path)
    a=p.parse_args()
    main(a.output.resolve(),a.study.resolve())
