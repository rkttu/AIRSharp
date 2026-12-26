"""Reconcile the scope retest against its budget, original failure, and actual artifacts."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal as D
import json
from pathlib import Path

from protocol015 import LABELS, STEPS, read, sha, write
from baseline import verify_locks
from gate015 import stage2
from measure_direct015 import summarize, verify
from scope_retest015 import FAILURE, ORIGINAL, OLD_LEDGER, RETEST, build_plan, improve, replay
from study015 import decode
from surface import prepare


def selection_schema(payload):
    return payload["text"]["format"]["schema"]["properties"]["commands"]["items"]["properties"]["select"]


def allows_empty_array(schema):
    array,=[branch for branch in schema["anyOf"] if branch["type"]=="array"]
    return array.get("minItems",0)==0


def negatives(original,archive,result,rows,name):
    frozen=verify_locks(original)
    view,scope,_=prepare(original,"Rhone",frozen["index"])
    _,outside,_=prepare(original,"Alpine",frozen["index"])
    old_request,=[r for r in read(ORIGINAL) if r["id"]==FAILURE]
    schema=selection_schema(old_request["payload"])
    updated=selection_schema(improve(old_request["payload"]))
    assert allows_empty_array(schema) and not allows_empty_array(updated)
    evidence=dict(schemaOldAdmitsEmpty=True,schemaImprovedAdmitsEmpty=False,negative={})
    for name,selection,missing,extra in (
        ("empty",[],len(scope),0),
        ("omission",scope[:-1],1,0),
        ("extra",scope+outside,0,1),
        ("not-interchangeable",scope[:-1]+outside,1,1),
        ("invalid-selector","all",0,0),
    ):
        # Alter the selection only, keeping the actual failing response as the fixture.
        fixture=read(archive/"trials"/FAILURE/"attempt-1"/"response.txt")
        fixture["commands"][-1]["select"]=selection
        detail={}
        try:
            decode(json.dumps(fixture),STEPS,scope,detail)
        except ValueError as error:
            assert str(error)==("scope-format" if name=="invalid-selector" else "scope")
            assert len(detail.get("missing",[]))==missing and len(detail.get("extra",[]))==extra
            evidence["negative"][name]=dict(gate=str(error),**detail)
        else:
            raise AssertionError(f"Negative scope case applied: {name}")
    try:
        prepare(original,"Rhone","0"*64)
    except ValueError:
        evidence["negative"]["unapproved-index"]={"gate":"index approval hash"}
    else:
        raise AssertionError("Wrong authorization hash was accepted")
    try:
        prepare(original,"No-approved-policy",frozen["index"])
    except ValueError:
        evidence["negative"]["unapproved-policy"]={"gate":"policy absent from approved index"}
    else:
        raise AssertionError("Unknown policy was accepted")

    history=replay(original,archive)
    history["originalPayload"]=old_request["payload"]
    history["responses"]=[(archive/"trials"/FAILURE/f"attempt-{n}"/"response.txt").read_bytes().decode("utf8")
                          for n in (1,2)]
    evidence["historicalReplay"]=history
    # Execute the dangerous behavioral variant only inside the same QuoteDesk isolation gate.
    green=next(r for r in rows if r["job"]["cohort"]=="main" and r["job"]["size"]==1 and
               r["attempts"] and r["attempts"][-1]["validation"]["ok"])
    attempt=green["attempts"][-1]["api"]["attempt"]
    previous=result/"trials"/green["job"]["id"]/f"attempt-{attempt}"/STEPS[0]
    active,case_scope,_=prepare(original,"Alpine",frozen["index"])
    negative=result/"negative"/(name+"-issued-amount-regression")
    negative.mkdir(parents=True)
    receipt={}
    with ThreadPoolExecutor(max_workers=2) as builders:
        try:
            stage2(original,result,dict(label="Alpine",scale=1),read(original/"hidden-targets.json"),
                   active["policy"],case_scope,dict(implementation="(add (mul tens 10) (if cash 0 digit))"),
                   previous,negative,builders,receipt)
        except ValueError as error:
            assert "issued oracle" in str(error) and receipt["compiled"]==1 and receipt["archived"]==0
            evidence["negative"]["issued-regression"]=dict(gate=str(error),**receipt)
        else:
            raise AssertionError("A retrospectively rounded issued amount was accepted")
    return evidence


def measure(original,archive,result,out,proof):
    ledger=read(result/"ledger.json")
    protocol=read(result/"protocol.json")
    assert read(archive/"protocol.json")["planSha256"]==sha(ORIGINAL)
    assert read(archive/"ledger.json")==read(OLD_LEDGER)
    assert protocol["preregistrationSha256"]==sha(RETEST)
    assert D(protocol["combinedCeilingUSD"])<=15 and D(ledger["cumulativeReserveUSD"])<=15
    assert D(ledger["cumulativeEstimateUSD"])==D(ledger["observedEstimateUSD"])+D(protocol["previousEstimateUSD"])
    rows=ledger["rows"]
    for row,expected in zip(rows,build_plan(),strict=True):
        assert row["job"]=={k:v for k,v in expected.items() if k!="payload"}
        assert len(row["attempts"])<=expected["attemptLimit"]
        if len(row["attempts"])==2:
            assert not row["attempts"][0]["validation"]["ok"] and expected["cohort"]=="main"
    isolated=verify(original,result,ledger)
    historic=[p for p in read(OLD_LEDGER)["rows"] if p["job"]["treatment"]=="batched-work"]
    refined=[r for r in rows if r["job"]["cohort"]=="main"]
    by_size={str(size):dict(old=summarize([x for x in historic if x["job"]["size"]==size]),
                            new=summarize([x for x in refined if x["job"]["size"]==size]))
              for size in LABELS}
    probes={name:summarize([r for r in rows if r["job"]["cohort"]==name])
            for name in ("probe-old","probe-fixed","probe-variant")}
    report=dict(before=summarize(historic),main=summarize(refined),bySize=by_size,probes=probes,all=summarize(rows),
                responseRequests=ledger["responseRequests"],counterRequests=ledger["countRequests"],wallSeconds=ledger["seconds"],
                cumulativeEstimateUSD=ledger["cumulativeEstimateUSD"],combinedCeilingUSD=protocol["combinedCeilingUSD"])
    validation=negatives(original,archive,result,rows,proof.stem)
    write(out,report)
    write(proof,dict(isolated=isolated,**validation))
    print(f"{len(validation['negative'])} negative checks; {len(isolated['byTrial'])} accepted isolated work bundles")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("original",type=Path)
    p.add_argument("archive",type=Path)
    p.add_argument("artifact",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("proof",type=Path)
    a=p.parse_args()
    measure(a.original.resolve(),a.archive.resolve(),a.artifact.resolve(),a.output,a.proof)
