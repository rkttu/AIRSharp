"""Audit actual direct call counts, approved state transitions and the Codex contrast."""
import argparse
from collections import Counter
from decimal import Decimal as D
import json
from pathlib import Path

from protocol015 import LABELS, ROOT, SCALES, STEPS, read, sha, write
from baseline import verify_locks
from measure import FIELDS, describe, divide
from responses015 import MAX_REQUESTS, estimate
from surface import prepare


def summarize(rows):
    attempts=[a for r in rows for a in r["attempts"]]
    ok=[r for r in rows if r["attempts"] and r["attempts"][-1]["validation"]["ok"]]
    usage=[a["api"]["usage"] for a in attempts if "usage" in a["api"]]
    tokens={field:sum(u[field] for u in usage) for field in FIELDS}
    costs={
        "observed":sum(estimate(u) for u in usage),
        "cold":(2*tokens["input_tokens"]+10*tokens["output_tokens"])/1_000_000,
        "uniform90":(.29*tokens["input_tokens"]+10*tokens["output_tokens"])/1_000_000
    }
    count=len(ok)
    missing=sum(a["api"]["responseSent"] and "usage" not in a["api"] for a in attempts)
    actual=[a["api"]["generationSeconds"] for a in attempts if "generationSeconds" in a["api"]]
    control=[a["api"]["preflightInput"] for a in attempts if type(a["api"].get("preflightInput")) is int]
    latency=sum(a["api"]["apiSeconds"]+a["validation"]["seconds"]-a["validation"]["queueSeconds"]
                for a in attempts)
    end_latency=sum(a["api"]["apiSeconds"]+a["validation"]["seconds"] for a in attempts)
    spent=sum(a["api"]["apiSeconds"] for a in attempts)
    return dict(assigned=len(rows),executed=sum(bool(r["attempts"]) for r in rows),
                first=sum(r["attempts"][0]["validation"]["ok"] for r in ok),passed=count,
                requests=sum(a["api"]["responseSent"] for a in attempts),retries=sum(a["api"]["attempt"]==2 for a in attempts),
                missingUsage=missing,tokens=tokens,reportedResponseIds=len({a["api"].get("responseId") for a in attempts
                        if a["api"].get("responseId")}),
                responseServiceTiers=sorted({a["api"]["serviceTier"] for a in attempts if a["api"].get("serviceTier")}),
                estimateObservedTotalUSD=str(costs["observed"]),
                estimatesPerAcceptedUSD={k:divide(float(v),count) if not missing else None for k,v in costs.items()},
                tokensPerAccepted=divide(tokens["input_tokens"]+tokens["output_tokens"],count) if not missing else None,
                seconds=dict(api=divide(spent,count),active=divide(latency,count),withVerificationQueue=divide(end_latency,count),
                             generationSample=describe(actual),countedInput=describe(control)),
                failureReasons=dict(Counter(a["validation"]["reason"] for a in attempts if not a["validation"]["ok"])),
                omittedScope=sum(len(a["validation"].get("missing",[])) for a in attempts),
                extraScope=sum(len(a["validation"].get("extra",[])) for a in attempts))


def verify(original,root,ledger):
    lock=verify_locks(original)
    reference=read(original/"baseline.json")
    for entry,digest in reference["images"].items():
        assert sha(original/"baseline"/entry/"candidate.dll")==digest
    frozen=read(root/"inputs.json")
    for path,expected in frozen["frozen"].items():
        assert sha(root/path)==expected
    events=[json.loads(line) for line in (root/"request-journal.jsonl").read_text(encoding="utf8").splitlines()]
    counts=[(e["id"],e["attempt"]) for e in events if e["route"]=="input_tokens" and e["event"]=="sent"]
    generated=[(e["id"],e["attempt"]) for e in events if e["route"]=="responses" and e["event"]=="sent"]
    assert len(set(counts))==len(counts)==ledger["countRequests"]<=MAX_REQUESTS
    assert len(set(generated))==len(generated)==ledger["responseRequests"]<=MAX_REQUESTS
    assert set(generated)<=set(counts)
    attempts=[a for row in ledger["rows"] for a in row["attempts"]]
    assert len(attempts)==len(counts)
    assert sum(a["api"]["attempt"]==2 for a in attempts)<=12
    assert { (a["api"]["id"],a["api"]["attempt"]) for a in attempts if a["api"]["responseSent"]}==set(generated)
    for a in attempts:
        if "usage" in a["api"]:
            assert estimate(a["api"]["usage"])==D(a["api"]["estimatedUSD"])
    assert sum(estimate(a["api"]["usage"]) for a in attempts if "usage" in a["api"])==D(ledger["observedEstimateUSD"])
    assert max(D(e["reservedUSD"]) for e in events)<=D("15")
    module_checks=Counter()
    details={}
    for row in ledger["rows"]:
        job=row["job"]
        attempts=row["attempts"]
        if not attempts or not attempts[-1]["validation"]["ok"] or job["treatment"]!="batched-work":
            continue
        final=attempts[-1]
        n=final["api"]["attempt"]
        base=root/"trials"/job["id"]/f"attempt-{n}"
        old,new=(base/stage for stage in STEPS)
        _,scope,_=prepare(original,LABELS[job["size"]],lock["index"])
        first={r["profile"]:r for r in read(old/"module-results.json")}
        second={r["id"]:r for r in read(new/"module-results.json")}
        assert set(first)==set(second)==set(scope) and len(scope)==job["size"]
        stage_counts=Counter()
        for id_ in scope:
            before,after=(dir_/"modules"/id_ for dir_ in (old,new))
            assert sha(before/"candidate.dll")==first[id_]["dllSha256"]
            assert sha(after/"candidate.dll")==second[id_]["dllSha256"]
            assert read(after/"approved-edit.json")["sourceSha256"]==sha(before/"candidate.air.json")
            assert first[id_]["matched"]==79 and second[id_]["matched"]==95
            assert first[id_]["archived"]==second[id_]["archived"]==3
            stage_counts.update(bundles=1,intermediate=79,final=95,issued=6)
        stage_counts["unaffected"]=sum(s["regressionMatched"] for s in final["validation"]["stages"])
        assert stage_counts["unaffected"]==474
        details[job["id"]]=dict(stage_counts)
        module_checks.update(stage_counts)
    return dict(originalInputs=len(lock["inputs"]),newFrozenFiles=len(frozen["frozen"]),baselineImages=len(reference["images"]),
                counters=len(counts),responses=len(generated),totals=dict(module_checks),byTrial=details)


def measure(original,artifact,output,proof):
    ledger=read(artifact/"ledger.json")
    assert ledger["responseRequests"]<=30 and D(ledger["reservedUSD"])<=15
    direct_proof=verify(original,artifact,ledger)
    rows=ledger["rows"]
    work=[r for r in rows if r["job"]["treatment"]=="batched-work"]
    minimum=[r for r in rows if r["job"]["treatment"]=="minimum"]
    codex=read(ROOT/"docs/evidence/air-amortization015/results.json")
    comparable={}
    for size in SCALES:
        direct=[r for r in work if r["job"]["size"]==size]
        comparable[str(size)]=dict(direct=summarize(direct),
                directNoCache=summarize([r for r in direct if not r["job"]["cacheRequested"]]),
                directExplicitCache=summarize([r for r in direct if r["job"]["cacheRequested"]]),
                codexBatch=codex["cells"][f"{size}/B"],codexScopeBound=codex["scopeBound"]["cells"][str(size)])
    write(output,dict(halt=ledger["halt"],wallSeconds=ledger["seconds"],total=summarize(rows),work=summarize(work),
                      controls=dict(plain=summarize([r for r in minimum if r["job"]["id"].endswith("-False")]),
                                    schema=summarize([r for r in minimum if r["job"]["id"].endswith("-True")]),
                                    codex=codex["controls"]["minimal"]),
                      cache=dict(noCache=summarize([r for r in work if not r["job"]["cacheRequested"]]),
                                 explicit=summarize([r for r in work if r["job"]["cacheRequested"]])),bySize=comparable,
                      historicalCodex=dict(batch=codex["arms"]["B"],scopeBound=codex["scopeBound"]["total"]),
                      reservedUSD=ledger["reservedUSD"]))
    write(proof,direct_proof)
    print(f"{direct_proof['responses']} responses, {direct_proof['counters']} counters, {len(direct_proof['byTrial'])} complete validated work bundles")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("original",type=Path)
    p.add_argument("artifact",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("proof",type=Path)
    a=p.parse_args()
    measure(a.original.resolve(),a.artifact.resolve(),a.output,a.proof)
