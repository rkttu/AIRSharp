"""Report accepted-unit costs, cache sensitivities and amortization from saved attempts."""
import argparse
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import mean, stdev
import json
import math
import subprocess

ROOT=Path(__file__).resolve().parents[3]
ARMS=("B","E","E+")
FEATURE=ROOT/"docs/evidence/policy-economics010"
FIELDS=("input_tokens","cached_input_tokens","cache_write_input_tokens","output_tokens","reasoning_output_tokens")
SCENARIOS=("observed","equal_cached","no_cache","double_output")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")


def cost(usage, scenario):
    i,c,w,o,_=(usage[key] for key in FIELDS)
    if scenario=="no_cache":
        c=w=0
    elif scenario=="equal_cached":
        c=min(i-w,23040)
    r=20 if scenario=="double_output" else 10
    return ((i-c-w)*2+c*.1+w*2.5+o*r)/1e6


def stats(stages):
    attempts=[a for stage in stages for a in stage["attempts"]]
    accepts=sum(stage["passed"] for stage in stages)
    first=sum(bool(stage["attempts"] and stage["attempts"][0]["verification"]["passed"]) for stage in stages)
    starts=sum(bool(stage["attempts"]) for stage in stages)
    usages=[]
    totals=Counter()
    by_scenario=Counter()
    misses=0
    for item in attempts:
        u=item["inference"]["usage"]
        if (not u or any(type(u.get(k)) is not int or u[k]<0 for k in FIELDS)
            or u[FIELDS[0]] < u[FIELDS[1]]+u[FIELDS[2]] or u[FIELDS[3]] < u[FIELDS[4]]):
            misses+=1
            continue
        usages.append(u)
        totals.update(u)
        by_scenario.update({k:cost(u,k) for k in SCENARIOS})

    def elapsed(a):
        return a["inference"]["seconds"]+a["verification"]["seconds"]+a["priorContextSeconds"]

    times=[sum(elapsed(a) for a in stage["attempts"]) for stage in stages if stage["attempts"]]
    trial_costs=[]
    for stage in stages:
        if stage["attempts"] and all(a["inference"]["usage"] in usages for a in stage["attempts"]):
            trial_costs.append(sum(cost(a["inference"]["usage"],"observed") for a in stage["attempts"]))
    mean_of=lambda key:mean([a[key] for a in attempts]) if attempts else None
    return dict(assigned=len(stages),started=starts,accepted=accepts,first=first,
                firstRate=first/len(stages),successRate=accepts/len(stages),attempts=len(attempts),retries=len(attempts)-starts,
                missingUsage=misses,usageTotals=dict(totals),usageByScenario=dict(by_scenario),
                cacheZero=sum(u[FIELDS[1]]==0 for u in usages),
                averagePromptBytes=mean_of("promptBytes"),averageResponseBytes=mean_of("responseBytes"),
                totalTokensPerAccepted=(totals[FIELDS[0]]+totals[FIELDS[3]])/accepts if accepts and not misses else None,
                observedTime=sum(times),inferenceTime=sum(a["inference"]["seconds"] for a in attempts),
                verificationTime=sum(a["verification"]["seconds"] for a in attempts),
                transformationTime=sum(a["verification"].get("transformationSeconds",0) for a in attempts),
                secondsPerAccepted=sum(times)/accepts if accepts else None,
                costPerAccepted={k:by_scenario[k]/accepts if accepts and not misses else None for k in SCENARIOS},
                observedAttemptChainSecondsRange=[min(times),max(times)] if times else [],
                observedAttemptChainSecondsStdev=stdev(times) if len(times)>=2 else None,
                observedAttemptChainUsdRange=[min(trial_costs),max(trial_costs)] if trial_costs else [],
                observedAttemptChainUsdStdev=stdev(trial_costs) if len(trial_costs)>=2 else None,
                observedCases=sum(a["verification"].get("cases",0) for a in attempts),
                matchedCases=sum(a["verification"].get("matches",0) for a in attempts),
                unchangedCases=sum(a["verification"].get("unchangedCases",0) for a in attempts),
                unchangedMatched=sum(a["verification"].get("unchangedMatches",0) for a in attempts),
                failures=dict(Counter(a["verification"].get("failure","unknown") for a in attempts if not a["verification"]["passed"])))


def summarize(result, phases):
    arms={arm:{stage:stats([row[stage] for row in result["rows"] if row["arm"]==arm]) for stage in phases}
          for arm in ARMS}
    threads=[attempt["inference"]["threadId"] for row in result["rows"] for stage in phases
             for attempt in row[stage]["attempts"] if attempt["inference"]["threadId"]]
    if len(set(threads))!=len(threads):
        raise ValueError("Inference threads were reused within the cohort.")
    return dict(arms=arms, distinctThreads=len(threads), wallSeconds=result["wallSeconds"],
                accountStop=result["accountStop"],rows=result["rows"],threadIds=threads)


def sensitivities(summary, fixed):
    rows=[]
    for control in ("B","E"):
        for phase in ("new","edit"):
            b,p=(summary["arms"][a][phase] for a in (control,"E+"))
            for scenario in SCENARIOS:
                left,right=(a["costPerAccepted"][scenario] for a in (b,p))
                shift=b["secondsPerAccepted"]-p["secondsPerAccepted"] if (
                    b["secondsPerAccepted"] is not None and p["secondsPerAccepted"] is not None) else None
                for paid_rate in (40,100):
                    for minutes in (0,15,60):
                        charge=(max(0,fixed["E+"]-fixed[control])/3600+minutes/60)*paid_rate
                        for blocked in (0,.25,1):
                            if left is None or right is None or (blocked>0 and shift is None):
                                saving=None
                            else:
                                saving=left-right+(shift or 0)*blocked*paid_rate/3600
                            rows.append(dict(baseline=control,phase=phase,scenario=scenario,usdPerHour=paid_rate,
                                extraAuthoringMinutes=minutes,blockedFraction=blocked,fixedPremiumUsd=charge,
                                estimatedSavingPerAccepted=saving,breakEven=math.ceil(charge/saving)
                                if saving is not None and saving>0 else None))
    return rows


def main(base, holdout, regression):
    baseline=summarize(read(base/"results.json"),("new","edit"))
    extra=summarize(read(holdout/"results.json"),("edit",)) if holdout else None
    if extra and set(extra["threadIds"]) & set(baseline["threadIds"]):
        raise ValueError("A holdout thread was reused.")
    bench=read(regression/"result.json")
    ready=sum(i["result"]["seconds"] for i in bench)
    old=read(base/"prepare.json")
    b,e=old["packageBuildSeconds"],old["airBuildAndCombinedVerificationSeconds"]
    def commit_time(ref):
        stamp=subprocess.check_output(["git","show","-s","--format=%cI",ref],cwd=ROOT,text=True).strip()
        return datetime.fromisoformat(stamp)

    baseline["manifest"]=read(base/"protocol.json")
    fixed={"B":b,"E":e,"E+":e+ready}
    data=dict(primary=baseline,holdout=extra, checks=bench,
        oneTimePreparationSeconds=fixed, policyPreflightSeconds=ready,
        implementationWindowSeconds=(commit_time("bb466c2")-commit_time("6f6dac7")).total_seconds(),
        sensitivity=sensitivities(baseline,fixed))
    write(FEATURE/"results.json",data)
    for title, table in (("primary",baseline),("holdout",extra)):
        if not table:
            continue
        for arm,stages in table["arms"].items():
            for stage,v in stages.items():
                print(title,arm,stage,v["first"],v["accepted"],v["attempts"],
                    v["averagePromptBytes"],v["averageResponseBytes"],v["secondsPerAccepted"],
                    v["costPerAccepted"],v["cacheZero"])
        print(title,"threads",table["distinctThreads"],"wall",table["wallSeconds"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("primary",type=Path)
    p.add_argument("regression",type=Path)
    p.add_argument("--holdout",type=Path)
    a=p.parse_args()
    main(a.primary,a.holdout,a.regression)
