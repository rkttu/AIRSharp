"""Compute per-operation and complete four-change maintenance costs from raw attempts."""
import argparse
from collections import Counter
from datetime import datetime
import json
import math
from pathlib import Path
from statistics import mean, stdev
import subprocess

ROOT=Path(__file__).resolve().parents[3]
SCENARIOS=("observed","equalCached","noCache","doubleOutput")
FIELDS=("input_tokens","cached_input_tokens","cache_write_input_tokens","output_tokens","reasoning_output_tokens")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save(path, value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n",encoding="utf-8",newline="\n")


def token_cost(usage,scenario):
    i,r,w,o,_=(usage[key] for key in FIELDS)
    if scenario=="equalCached":
        r=min(i-w,23040)
    elif scenario=="noCache":
        r=w=0
    return (2*(i-r-w)+.1*r+2.5*w+(20 if scenario=="doubleOutput" else 10)*o)/10**6


def elapsed(item):
    return item["inference"]["seconds"]+item["verification"]["seconds"]


def good_usage(u):
    return (isinstance(u,dict) and all(type(u.get(k)) is int and u[k]>=0 for k in FIELDS) and
            u["input_tokens"]>=u["cached_input_tokens"]+u["cache_write_input_tokens"] and
            u["output_tokens"]>=u["reasoning_output_tokens"])


def stats(groups):
    attempts=[a for group in groups for a in group["attempts"]]
    accepted=sum(group["passed"] for group in groups)
    first=sum(bool(group["first"]) for group in groups)
    totals=Counter()
    costs=Counter()
    missing=0
    for a in attempts:
        usage=a["inference"]["usage"]
        if good_usage(usage):
            totals.update(usage)
            costs.update({scenario:token_cost(usage,scenario) for scenario in SCENARIOS})
        else:
            missing+=1

    times=[sum(elapsed(a) for a in group["attempts"]) for group in groups if group["attempts"]]
    observed_costs=[sum(token_cost(a["inference"]["usage"],"observed") for a in group["attempts"]) for group in groups
                    if group["attempts"] and all(good_usage(a["inference"]["usage"]) for a in group["attempts"])]
    elapsed_total=sum(times)
    return dict(assigned=len(groups),first=first,accepted=accepted,attempts=len(attempts),missingUsage=missing,
        phaseTokenTotals=dict(totals), tokensPerAccepted=(totals["input_tokens"]+totals["output_tokens"])/accepted
        if accepted and not missing else None,
        costPerAccepted={s:costs[s]/accepted if accepted and not missing else None for s in SCENARIOS},
        meanPromptBytes=mean(a["promptBytes"] for a in attempts) if attempts else None,
        meanResponseBytes=mean(a["responseBytes"] for a in attempts) if attempts else None,
        inferenceSeconds=sum(a["inference"]["seconds"] for a in attempts),
        verificationSeconds=sum(a["verification"]["seconds"] for a in attempts),
        secondsPerAccepted=elapsed_total/accepted if accepted else None,elapsedSeconds=elapsed_total,
        costStdev=stdev(observed_costs) if len(observed_costs)>1 else None,
        secondsStdev=stdev(times) if len(times)>1 else None,
        secondsRange=[min(times),max(times)] if times else [],
        hostCases=sum(a["verification"].get("hostCases",0) for a in attempts),
        hostMatches=sum(a["verification"].get("hostMatches",0) for a in attempts),
        isolatedCases=sum(a["verification"].get("isolatedCases",0) for a in attempts),
        failures=dict(Counter(a["verification"].get("failure","unknown") for a in attempts if not a["verification"]["passed"])))


def group(row):
    copies=row["attempts"]
    return dict(attempts=copies,passed=row["passed"],first=bool(copies and copies[0]["verification"]["passed"]))


def sensitivity(rows, setup):
    out=[]
    for group in rows:
        full,patch=group["full"],group["structured"]
        for scenario in SCENARIOS:
            f,p=(arm["costPerAccepted"][scenario] for arm in (full,patch))
            t=full["secondsPerAccepted"]-patch["secondsPerAccepted"] if full["secondsPerAccepted"] is not None and patch["secondsPerAccepted"] is not None else None
            for rate in (40,100):
                for work in (0,15,60):
                    for fraction in (0,.25,1):
                        fixed=(setup/3600+work/60)*rate
                        saving=f-p+(t or 0)*fraction*rate/3600 if f is not None and p is not None and (not fraction or t is not None) else None
                        out.append(dict(group=group["group"],scenario=scenario,dollarsPerHour=rate,additionalSetupMinutes=work,
                             waitingFraction=fraction,fixedUsd=fixed,variableSaving=saving,
                             breakEven=math.ceil(fixed/saving) if saving and saving>0 else None))
    return out


def main(base, regression, output):
    run=read(base/"benchmark-results.json")
    rows=run["rows"]
    threads=[a["inference"]["threadId"] for row in rows for a in row["attempts"] if a["inference"]["threadId"]]
    if len(set(threads))!=len(threads):
        raise RuntimeError("A thread ID was repeated.")
    stage_results={}
    orders=[]
    chains={}
    for mode in ("full","structured","legacy"):
        stage_results[mode]={stage:stats([group(r) for r in rows if r["mode"]==mode and r["stage"]==stage])
                             for stage in range(1,2 if mode=="legacy" else 5)}
    for mode in ("full","structured"):
        groups=[]
        for repeat in range(1,5):
            selected=[r for r in rows if r["mode"]==mode and r["block"]==repeat]
            grouped=[group(r) for r in selected]
            groups.append(dict(attempts=[a for g in grouped for a in g["attempts"]],
                               passed=len(grouped)==4 and all(g["passed"] for g in grouped),
                               first=len(grouped)==4 and all(g["first"] for g in grouped)))
        chains[mode]=stats(groups)
    for stage in range(1,5):
        for repeat in range(1,5):
            pair=[r for r in rows if r["stage"]==stage and r["block"]==repeat and r["mode"]!="legacy"]
            if len(pair)==2 and all(p["attempts"] for p in pair):
                orders.append(dict(stage=stage,block=repeat,plannedFirst=pair[0]["mode"],
                                   startedFirst=min(pair,key=lambda r:r["attempts"][0]["inference"]["startedAt"])["mode"]))
    reg=read(regression/"summary.json")
    prep=sum(row["seconds"] for row in reg)
    def commit_time(revision):
        return datetime.fromisoformat(subprocess.check_output(["git","show","-s","--format=%cI",revision],cwd=ROOT,text=True).strip())
    authored=(commit_time("6b5f347")-commit_time("e2188e3")).total_seconds()
    save(output,dict(stages=stage_results,chains=chains,orderedPairs=orders,distinctThreads=len(threads),
                     benchmarkWallSeconds=run["wallSeconds"],cases=reg,measuredPreflightSeconds=prep,elapsedEditorSetupWindowSeconds=authored,
                     sensitivity=sensitivity([dict(group="four-changes",**chains)],prep),
                     protocol=read(base/"benchmark-protocol.json"),attempts=rows))
    for mode,results in stage_results.items():
        for stage,result in results.items():
            print(mode,stage,result["first"],result["accepted"],result["attempts"],result["tokensPerAccepted"],
                  result["secondsPerAccepted"],result["costPerAccepted"],result["meanResponseBytes"])
    for mode,result in chains.items():
        print("chain",mode,result["tokensPerAccepted"],result["secondsPerAccepted"],result["costPerAccepted"])
    print("preflight",prep,"wall",run["wallSeconds"],"threads",len(threads),"order",Counter(o["startedFirst"] for o in orders))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("base",type=Path)
    p.add_argument("regression",type=Path)
    p.add_argument("output",type=Path)
    args=p.parse_args()
    main(args.base,args.regression,args.output)
