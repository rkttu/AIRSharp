"""Summarize booked attempts without double-counting cached or reasoning tokens."""
import argparse
from collections import Counter
from datetime import datetime
import json
import math
from pathlib import Path
from statistics import median

ARMS="ABCDE"
BASE=(2.00,0.10,2.50,10.00)
SCENARIOS={"api-standard":BASE,"no-cache-discount":(2.,2.,2.,10.),"double-output-rate":(2.,.1,2.5,20.)}
FIELDS=("input_tokens","cached_input_tokens","cache_write_input_tokens","output_tokens","reasoning_output_tokens")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def metrics(trials):
    attempts=[a for trial in trials for a in trial["attempts"]]
    accepted=sum(t["passed"] for t in trials)
    starts=sum(bool(t["attempts"]) for t in trials)
    sums=Counter()
    missing=0
    measured_cost=Counter()
    for a in attempts:
        usage=a["inference"]["usage"]
        if usage is None or any(not isinstance(usage.get(k),int) for k in ("input_tokens","output_tokens")):
            missing+=1
            continue
        observed={k:usage.get(k,0) for k in FIELDS}
        if (any(not isinstance(v,int) or v<0 for v in observed.values()) or
            observed["input_tokens"]<observed["cached_input_tokens"]+observed["cache_write_input_tokens"] or
            observed["reasoning_output_tokens"]>observed["output_tokens"]):
            missing+=1
            continue
        sums.update(observed)
        i,c,w,o,_=(observed[field] for field in FIELDS)
        for name,(ri,rc,rw,ro) in SCENARIOS.items():
            measured_cost[name]+=((i-c-w)*ri+c*rc+w*rw+o*ro)/1e6

    def elapsed(a):
        return a["inference"]["seconds"]+a["verification"]["seconds"]

    trial_times=[sum(elapsed(a) for a in t["attempts"]) for t in trials if t["attempts"]]
    med=median(trial_times) if trial_times else None
    failures=Counter(a["verification"].get("failure") for a in attempts if not a["verification"]["passed"])
    first=sum(bool(t["attempts"] and t["attempts"][0]["verification"]["passed"]) for t in trials)
    all_time=sum(trial_times)
    return dict(assigned=len(trials),started=starts,firstAccepted=first,accepted=accepted,attempts=len(attempts),
        retries=len(attempts)-starts,requestUsageMissing=missing,
        observedTokens=dict(sums),usageByScenario=dict(measured_cost),firstRate=first/len(trials),
        overallRate=accepted/len(trials),acceptedAmongStarted=accepted/starts if starts else None,
        estimatedTokenCostPerAccepted={name:value/accepted if accepted and not missing else None
                                      for name,value in measured_cost.items()},
        tokensPerAccepted=(sums["input_tokens"]+sums["output_tokens"])/accepted if accepted and not missing else None,
        seconds=all_time,inferenceSeconds=sum(a["inference"]["seconds"] for a in attempts),
        verificationSeconds=sum(a["verification"]["seconds"] for a in attempts),
        secondsPerAccepted=all_time/accepted if accepted else None,medianAttemptChainSeconds=med,
        rangeAttemptChainSeconds=[min(trial_times),max(trial_times)] if trial_times else [],
        observedCases=sum(a["verification"].get("cases",0) for a in attempts),
        matchedCases=sum(a["verification"].get("matches",0) for a in attempts),
        unchangedCases=sum(a["verification"].get("unchangedCases",0) for a in attempts),
        unchangedMatched=sum(a["verification"].get("unchangedMatches",0) for a in attempts),
        failures=failures)


def break_even(report,prepare):
    # The prep timer bundles AIR packaging and combined smoke verification and is a conservative Air setup proxy.
    fixed_seconds={"A":0,"B":prepare["packageBuildSeconds"],"C":0,
                   "D":prepare["airBuildAndCombinedVerificationSeconds"],
                   "E":prepare["airBuildAndCombinedVerificationSeconds"]}
    output=[]
    for base,candidate in (("A","B"),("C","D"),("D","E"),("B","E")):
        for phase in ("new","edit"):
            left,right=(report[k][phase] for k in (base,candidate))
            for scenario in SCENARIOS:
                l=left["estimatedTokenCostPerAccepted"].get(scenario)
                r=right["estimatedTokenCostPerAccepted"].get(scenario)
                saving=l-r if l is not None and r is not None else None
                for rate in (40,100):
                    for additional in (0,15,60):
                        premium=(max(0,fixed_seconds[candidate]-fixed_seconds[base])/3600+additional/60)*rate
                        for blocked_fraction in (0,0.25,1):
                            left_time,right_time=(m["secondsPerAccepted"] for m in (left,right))
                            time_saving = (left_time-right_time)*rate/3600*blocked_fraction if (
                                left_time is not None and right_time is not None) else None
                            all_saving = saving+time_saving if saving is not None and time_saving is not None else None
                            repeats=max(1,math.ceil(premium/all_saving)) if all_saving is not None and all_saving>0 else None
                            output.append(dict(baseline=base,candidate=candidate,stage=phase,scenario=scenario,
                                laborDollarsPerHour=rate,extraAuthoringMinutes=additional,fixedPremiumEstimate=premium,
                                blockedTimeFraction=blocked_fraction,perAcceptedTokenSaving=saving,
                                perAcceptedTimeSavingEstimate=time_saving,perAcceptedTotalSavingEstimate=all_saving,
                                breakEven=repeats))
    return output


def main(base, output):
    result=read(base/"results.json")
    setup=read(base/"prepare.json")
    protocol=read(base/"protocol.json")
    collected=result["rows"]
    threads=[a["inference"]["threadId"] for row in collected for phase in ("new","edit") for a in row[phase]["attempts"]
             if a["inference"]["threadId"]]
    if len(threads)!=len(set(threads)):
        raise RuntimeError("An inference thread was reused.")
    result["distinctThreadIds"]=len(threads)
    result["plannedOrder"]=protocol["schedule"]
    result["preparation"]=setup
    result["implementationAndPreparationWindowSeconds"]=(
        datetime.fromisoformat(protocol["frozenAt"])-datetime.fromisoformat("2026-12-25T12:36:31.916781+00:00")).total_seconds()
    result["perArm"]={arm:{phase:metrics([t[phase] for t in collected if t["arm"]==arm]) for phase in ("new","edit")} for arm in ARMS}
    result["poolByArm"]={arm:metrics([t[phase] for t in collected if t["arm"]==arm for phase in ("new","edit")]) for arm in ARMS}
    result["breakEven"]=break_even(result["perArm"],setup)
    result["costScenariosPerMillion"]=SCENARIOS
    result["extraWasm"]=read(base/"wasm-extra.json") if (base/"wasm-extra.json").is_file() else None
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")
    for arm,phases in result["perArm"].items():
        for stage,data in phases.items():
            print(arm,stage,*(data[k] for k in ("firstAccepted","accepted","attempts","requestUsageMissing",
                                                   "tokensPerAccepted","secondsPerAccepted")),
                  data["estimatedTokenCostPerAccepted"].get("api-standard"))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact_dir",type=Path)
    parser.add_argument("summary",type=Path)
    args=parser.parse_args()
    main(args.artifact_dir,args.summary)
