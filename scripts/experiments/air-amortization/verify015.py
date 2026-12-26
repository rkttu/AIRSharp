"""Check transaction scopes and both binaries without altering the original corpus."""
import argparse
from collections import Counter
import json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

from protocol015 import SCHEMA, BOUND_SCHEMA, STEPS, SCALES, read, sha, write
from baseline import verify_locks
from fixture import expected
from gate015 import oracle2, stage2
from runtime import isolated
from study015 import decode
from surface import prepare


def step_directory(artifact,trial,stage):
    groups=[r for r in trial["attempts"] if r["status"]=="passed" and stage in r["commands"]]
    assert len(groups)==1
    group=groups[0]
    return artifact/"trials"/trial["id"]/f"g{group['group']}-attempt-{group['attempt']}"/stage


def verify(original,base,proof):
    locked=verify_locks(original)
    old=read(original/"baseline.json")
    for entry,digest in old["images"].items():
        assert sha(original/"baseline"/entry/"candidate.dll")==digest
    data=read(original/"hidden-targets.json")
    targets={p["id"]:p for p in data["profiles"]}
    validation={}
    for artifact in (base,base/"scope-bound"):
        names={}
        dataset=read(artifact/"inputs.json")
        for p,stamp in dataset["frozen"].items():
            assert sha(artifact/p)==stamp
        for trial in read(artifact/"ledger.json")["rows"]:
            if trial["status"]!="passed":
                continue
            before=step_directory(artifact,trial,STEPS[0])
            after=step_directory(artifact,trial,STEPS[1])
            _,scope,_=prepare(original,trial["label"],locked["index"])
            first={x["profile"]:x for x in read(before/"module-results.json")}
            last={x["id"]:x for x in read(after/"module-results.json")}
            assert set(first)==set(last)==set(scope) and len(scope)==trial["scale"]
            totals=Counter()
            for id_ in scope:
                a=before/"modules"/id_
                b=after/"modules"/id_
                assert sha(a/"candidate.dll")==first[id_]["dllSha256"]
                assert sha(b/"candidate.dll")==last[id_]["dllSha256"]
                assert read(b/"approved-edit.json")["sourceSha256"]==sha(a/"candidate.air.json")
                assert first[id_]["archived"]==last[id_]["archived"]==3
                assert first[id_]["matched"]==79 and last[id_]["matched"]==95
                totals.update(mid=79,final=95,archivesMid=3,archivesFinal=3,linked=1)
            names[trial["id"]]=dict(**totals,scope=trial["scale"])
        validation[artifact.name]=names

    checks={}
    valid=dict(id=STEPS[0],implementation="0",select="callers",forward=["cash","issued"])
    def reject(name,raw,stage=STEPS[:1],scope=("q_0000000",),bound=False):
        receipt={}
        try:
            decode(raw,stage,scope,receipt,bound)
        except ValueError as error:
            checks[name]=dict(reason=str(error),**receipt)
        else:
            raise AssertionError(name)
    reject("malformed","unparseable")
    reject("wrongId",json.dumps({"commands":[dict(valid,id="typo")]}))
    reject("wrongOrder",json.dumps({"commands":[dict(valid,id=STEPS[1]),valid]}),STEPS)
    reject("scopeOmission",json.dumps({"commands":[dict(valid,select=[])]}))
    reject("overScope",json.dumps({"commands":[dict(valid,select=["q_0000000","q_0000001"])]}))
    reject("boundScopeAuthority",json.dumps({"commands":[valid]}),bound=True)
    reject("wrongForwarding",json.dumps({"commands":[dict(valid,forward=["issued","cash"])]}))
    assert SCHEMA["properties"]["commands"]["items"]["properties"]["id"]["enum"]==list(STEPS)
    assert "select" not in BOUND_SCHEMA["properties"]["commands"]["items"]["properties"]

    accepted=[(artifact,t) for artifact in (base,base/"scope-bound") for t in read(artifact/"ledger.json")["rows"]
              if t["status"]=="passed"]
    for scale in SCALES:
        artifact,trial=next((artifact,t) for artifact,t in accepted if t["scale"]==scale)
        before=step_directory(artifact,trial,STEPS[0])
        after=step_directory(artifact,trial,STEPS[1])
        _,scope,_=prepare(original,trial["label"],locked["index"])
        id_=scope[0]
        fee=targets[id_]["surcharge"]
        samples=[[tens-fee,digit,cash,issued] for tens,digit in ((19,9),(20,0),(20,1))
                 for cash in (False,True) for issued in (False,True)]
        intermediate=[dict(method="StatementTotal",args=args,expected=expected(args,fee,True)) for args in samples]
        final=[dict(method="StatementTotal",args=args,expected=oracle2(args,fee)) for args in samples]
        check1=isolated(before/"modules"/id_/"candidate.dll",intermediate)
        check2=isolated(after/"modules"/id_/"candidate.dll",final)
        assert check1["ok"] and check2["ok"]
        checks[f"crossState-{scale}"]=dict(profile=id_,sample=next((dict(args=a["args"],before=a["expected"],after=b["expected"])
             for a,b in zip(intermediate,final,strict=True) if a["expected"]!=b["expected"])),
             intermediate=check1["matched"],final=check2["matched"])

    artifact,trial=next((a,t) for a,t in accepted if t["scale"]==1)
    context,scope,_=prepare(original,trial["label"],locked["index"])
    previous=step_directory(artifact,trial,STEPS[0])
    defect="(add (mul tens 10) (if cash (if (lt digit 3) 0 5) digit))"
    failed={}
    negative=base/"negative"/(proof.stem+"-retrospective-round")
    negative.mkdir(parents=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        try:
            stage2(original,artifact,trial,data,context["policy"],scope,dict(implementation=defect),
                   previous,negative,pool,failed)
        except ValueError as error:
            assert "issued oracle" in str(error) and failed["compiled"]==1 and failed["approved"]==0
            checks["issuedPolicyRejection"]=dict(reason=str(error),**failed)
        else:
            raise AssertionError("Retrospective rounding was accepted")
    verify_locks(original)
    write(proof,dict(baselineDLLs=len(old["images"]),signals=checks,accepted=validation))
    print(len(checks),"verification checks",sum(len(rows) for rows in validation.values()),"accepted two-state batches")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("original",type=Path)
    p.add_argument("artifact",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    verify(a.original.resolve(),a.artifact.resolve(),a.output)
