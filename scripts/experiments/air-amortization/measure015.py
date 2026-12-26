"""Aggregate observed usage and costs per fully accepted two-state transaction."""
import argparse
from collections import Counter
import math
from pathlib import Path

from protocol015 import ARMS, SCALES, read, write
from measure import FIELDS, RATES, cost, describe, divide


def summarize(rows):
    passed=sum(r["status"]=="passed" for r in rows)
    first=sum(r["status"]=="passed" and all(a["attempt"]==1 for a in r["attempts"]) for r in rows)
    started=[r for r in rows if r["attempts"]]
    attempts=[a for r in rows for a in r["attempts"]]
    states=[dict(s,declaredStage=a["commands"][pos]) for a in attempts for pos,s in enumerate(a["states"])]
    turns=[t for r in rows for t in r["turns"]]
    usage=[t["usage"] for t in turns if t["usage"] is not None]
    data_complete=len(turns)==len(usage)
    tokens={field:sum(u[field] for u in usage) for field in FIELDS}
    estimates={kind:sum(cost(u,kind) for u in usage) for kind in ("observed","equal","cold")}
    uniform=sum(.29*u["input_tokens"]+10*u["output_tokens"] for u in usage)/1_000_000
    perf={
        "setupPerAccepted":divide(sum(r["attempts"][0]["context"]["seconds"] for r in started),passed),
        "verificationPerAccepted":divide(sum(s["seconds"]-s.get("queueSeconds",0) for s in states),passed),
        "inferencePerAccepted":divide(sum(t["seconds"] for t in turns),passed),
        "queuePerAccepted":divide(sum(r["queueSeconds"] for r in started),passed),
        "activeSecondsPerAccepted":divide(sum(r["seconds"] for r in started),passed),
        "endToEndSecondsPerAccepted":divide(sum(r["secondsWithQueue"] for r in started),passed),
        "sampleActiveSeconds":describe([r["seconds"] for r in started]),
        "sampleTotalTokens":describe([sum(t["usage"]["input_tokens"]+t["usage"]["output_tokens"]
                                           for t in r["turns"] if t["usage"]) for r in started])
    }
    by_turn={}
    for g in (1,2):
        traces=[r["turns"][a["turn"]-1] for r in rows for a in r["attempts"] if a["group"]==g and "turn" in a]
        observed=[t["usage"] for t in traces if t["usage"]]
        by_turn[str(g)]=dict(turns=len(traces),reported=len(observed),
            input=describe([u["input_tokens"] for u in observed]),cacheRead=describe([u["cached_input_tokens"] for u in observed]),
            cacheWrite=describe([u["cache_write_input_tokens"] for u in observed]))
    return dict(assigned=len(rows),started=len(started),first=first,passed=passed,
      retries=sum(a["attempt"]>1 for a in attempts),requests=len(turns),threadCount=len({t["threadId"] for t in turns if t["threadId"]}),
      verifiedResumes=sum(t["requestedResume"] and t["requestedResume"]==t["threadId"] for t in turns if t["requestedResume"]),
      missingUsage=len(turns)-len(usage),tokens=tokens,failures=dict(Counter(a["failure"] for a in attempts if a["failure"])),
      missingScopes=sum(len(a["missing"]) for a in attempts),extraScopes=sum(len(a["extra"]) for a in attempts),
      payloadBytes=dict(contract=sum(a["contractBytes"] for a in attempts),tasks=sum(a["taskBytes"] for a in attempts),
                        diagnostics=sum(a["diagnosticBytes"] for a in attempts),
                        returned=sum(t.get("visibleBytes") or 0 for t in turns)),
      verifiedStates=[dict(id=stage,n=sum(s["declaredStage"]==stage and s["status"]=="passed" for s in states),
                           compiled=sum(s.get("compiled",0) for s in states if s["declaredStage"]==stage),
                           changed=sum(s.get("changedMatched",0) for s in states if s["declaredStage"]==stage and s["status"]=="passed"),
                           regression=sum(s.get("regressionMatched",0) for s in states if s["declaredStage"]==stage and s["status"]=="passed"),
                           archived=sum(s.get("archived",0) for s in states if s["declaredStage"]==stage and s["status"]=="passed"))
                      for stage in ("cash-rounding","floor-guard")],
      usageByGroup=by_turn,perf=perf,
      tokensPerAccepted=divide(tokens["input_tokens"]+tokens["output_tokens"],passed) if data_complete else None,
      observedTotalUSD=estimates["observed"],
      estimatesUSD={k:divide(v,passed) if data_complete else None for k,v in dict(**estimates,uniform90=uniform).items()})


def compare(before,after,seconds):
    result={}
    for scenario in before["estimatesUSD"]:
        a,b=before["estimatesUSD"][scenario],after["estimatesUSD"][scenario]
        if a is None or b is None:
            result[scenario]=None
            continue
        saving=a-b
        result[scenario]=dict(savedUSD=saving,
            editsToRecoverIndexAt60PerHour=math.ceil(seconds*60/3600/saving) if saving>0 else None,
            editsToRecover100=math.ceil(100/saving) if saving>0 else None)
    return result


def controls(base):
    rows=read(base/"control-final"/"minimal.json")
    matched={}
    for setting in (False,True):
        items=[r["turn"] for r in rows if r["structured"]==setting and r["ok"] and r["turn"]["usage"]]
        matched[str(setting).lower()]=dict(input=describe([t["usage"]["input_tokens"] for t in items]),
            cached=describe([t["usage"]["cached_input_tokens"] for t in items]),
            output=describe([t["usage"]["output_tokens"] for t in items]),seconds=describe([t["seconds"] for t in items]))
    return dict(minimal=matched,resume=read(base/"control-final"/"resume.json"))


def measure(base,original):
    ledger=read(base/"ledger.json")
    verified=read(base/"usage-audit.json")["usageByTrial"]
    rows=[]
    for raw in ledger["rows"]:
        if raw["arm"]!="R":
            rows.append(raw)
            continue
        parts=verified[raw["id"]]
        turns=[dict(t,usage=check["verifiedDelta"] if check else None)
               for t,check in zip(raw["turns"],parts,strict=True)]
        rows.append(dict(raw,turns=turns))
    cells={f"{size}/{arm}":summarize([r for r in rows if r["scale"]==size and r["arm"]==arm])
        for size in SCALES for arm in ARMS}
    contrasts=(("P","S"),("S","K"),("K","B"),("K","R"),("P","B"),("P","R"))
    prep=read(original/"inputs.json")["sizes"]["seconds"]
    bound=base/"scope-bound"/"ledger.json"
    supplemental=None
    if bound.is_file():
        extra=read(bound)
        by_size={str(size):summarize([r for r in extra["rows"] if r["scale"]==size]) for size in SCALES}
        supplemental=dict(total=summarize(extra["rows"]),elapsedSeconds=extra["seconds"],accountStop=extra["accountStop"],
            cells=by_size,contrasts={f"{size}/{arm}->B-prime":
                compare(cells[f"{size}/{arm}"],by_size[str(size)],prep) for size in SCALES for arm in ("P","K")})
    cache=base/"cache-probe"/"observations.json"
    return dict(rates=RATES,accountStop=ledger["accountStop"],elapsedSeconds=ledger["seconds"],indexPrepSeconds=prep,
      controls=dict(**controls(base),resumeUsage=verified["control"]),all=summarize(rows),cells=cells,
      arms={arm:summarize([r for r in rows if r["arm"]==arm]) for arm in ARMS},
      comparisons={f"{n}/{a}->{b}":compare(cells[f"{n}/{a}"],cells[f"{n}/{b}"],prep)
                   for n in SCALES for a,b in contrasts},scopeBound=supplemental,
      cacheProbe=read(cache) if cache.is_file() else None)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("artifact",type=Path)
    p.add_argument("original",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    write(a.output,measure(a.artifact,a.original))
