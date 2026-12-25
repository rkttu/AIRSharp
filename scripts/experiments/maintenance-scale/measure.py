"""Compute per-accepted maintenance cost from all prescribed attempts, including failures."""
import argparse
from collections import Counter
import math
from pathlib import Path
from statistics import mean, stdev

from corpus import MODES, SCALES, read, write

RATES = (2.0, 0.10, 2.50, 10.0)
EQUAL_CACHE = 23040
FIELDS = ("input_tokens","cached_input_tokens","cache_write_input_tokens","output_tokens","reasoning_output_tokens")


def divide(numerator, denominator):
    return numerator/denominator if denominator else None


def cost(usage, mode, output_rate=RATES[-1]):
    input_, cached, written, output, reasoning = [usage[key] for key in FIELDS]
    if not 0 <= cached+written <= input_ or not 0 <= reasoning <= output:
        raise ValueError("Invalid or overlapping token fields in the provider receipt")
    if mode == "cold":
        cached, written = 0, 0
    elif mode == "equal":
        cached, written = min(EQUAL_CACHE, input_), 0
    return ((input_-cached-written)*RATES[0]+cached*RATES[1]+written*RATES[2]+output*output_rate)/1_000_000


def describe(values):
    return dict(n=len(values), mean=mean(values) if values else None,
                sampleSD=stdev(values) if len(values)>1 else None,
                min=min(values) if values else None, max=max(values) if values else None)


def summarize(rows):
    success = sum(r["status"]=="passed" for r in rows)
    first = sum(r["attempts"] and r["attempts"][0]["status"]=="passed" or False for r in rows)
    attempts = [attempt for row in rows for attempt in row["attempts"]]
    turns = [t for a in attempts for t in a["inferences"]]
    usages = [t["usage"] for t in turns if t["usage"] is not None]
    valid_tokens = len(usages) == len(turns)
    tokens = {k:sum(usage[k] for usage in usages) for k in FIELDS}
    pairs = [(r,[t["usage"] for a in r["attempts"] for t in a["inferences"] if t["usage"] is not None])
             for r in rows if r["attempts"]]
    amount = {p:sum(cost(t,p) for t in usages) for p in ("observed","cold","equal")}
    observation = [sum(t["input_tokens"]+t["output_tokens"] for t in usage) for _,usage in pairs]
    total_times = [r["seconds"] for r, _ in pairs]
    retrieval = [a["retrieval"] for a in attempts if "retrieval" in a]
    return dict(assigned=len(rows), started=len(pairs), first=first, passed=success, retries=len(attempts)-len(pairs),
                attempts=len(attempts), failures=dict(Counter(a["step"] for a in attempts if a["status"]!="passed")),
                threads=len({t["threadId"] for t in turns if t["threadId"]}), turns=len(turns),
                missingTokenReceipts=len(turns)-len(usages), tokens=tokens,
                tokenPerAccepted=divide(sum(observation),success) if valid_tokens else None,
                costsPerAccepted={k:divide(v,success) if valid_tokens else None for k,v in amount.items()},
                observedDoubleOutputPerAccepted=divide(sum(cost(t,"observed",20) for t in usages),success) if valid_tokens else None,
                totalCosts=amount, secPerAccepted=divide(sum(total_times),success),
                allTrialSeconds=describe(total_times), allTrialTokens=describe(observation) if valid_tokens else None,
                inferenceSeconds=describe([t["seconds"] for t in turns]), retrievals=len(retrieval),
                retrievalSeconds=describe([r["totalSeconds"] for r in retrieval]),
                rgSeconds=describe([r["searchSeconds"] for r in retrieval if "searchCommand" in r]),
                sourceBytes=describe([r["sourceBytes"] for r in retrieval]),
                contractBytes=describe([r["contractBytes"] for r in retrieval]),
                indexBytes=describe([r["indexBytes"] for r in retrieval]),
                responseBytes=describe([a["toolResponseBytes"] for a in attempts if "toolResponseBytes" in a]),
                rootCount=describe([r["closure"] for r in retrieval]),
                instructionsBytes=sum(a.get("discoveryInstructionBytes",0)+a.get("editingInstructionBytes",0) for a in attempts),
                requiredTextBytes=sum(a.get("commonRequirementBytes",0)*len(a["inferences"]) for a in attempts),
                changedAssertions=sum(a.get("changedMatched",0) for a in attempts if a["status"]=="passed"),
                regressionAssertions=sum(a.get("regressionMatched",0) for a in attempts if a["status"]=="passed"))


def ratios(cells):
    def compare(a,b):
        return divide(a,b) if a is not None and b is not None else None
    result = {}
    for mode in MODES:
        first = cells[f"1/{mode}"]
        result[mode] = {scale:{measure:compare(cells[f"{scale}/{mode}"][measure],first[measure])
                               for measure in ("secPerAccepted","tokenPerAccepted")}
                        for scale in (10,100)}
        for scale in (10,100):
            result[mode][scale]["costRatios"] = {
                k:compare(cells[f"{scale}/{mode}"]["costsPerAccepted"][k],v)
                for k,v in first["costsPerAccepted"].items()}
    return result


def preparation(cells, sizes):
    result = {}
    for scale in SCALES:
        prep = sizes[str(scale)]["indexSeconds"]
        indexed = cells[f"{scale}/index"]
        for baseline in ("cs","air"):
            reference = cells[f"{scale}/{baseline}"]
            if reference["passed"]==0 or indexed["passed"]==0:
                continue
            time_saved = reference["secPerAccepted"]-indexed["secPerAccepted"]
            rate = 60/3600
            costs = {}
            for mode,cost_ in reference["costsPerAccepted"].items():
                compared = indexed["costsPerAccepted"][mode]
                if cost_ is not None and compared is not None:
                    saving = cost_-compared
                    costs[mode] = dict(saving=saving, breaksEven=math.ceil(prep*rate/saving) if saving>0 else None)
            result[f"{scale}/{baseline}"] = dict(preparationSeconds=prep, secondsSaved=time_saved,
                timeBreaksEven=math.ceil(prep/time_saved) if time_saved>0 else None, estimates=costs)
    return result


def measure(base):
    ledger = read(base/"ledger.json")
    baseline = read(base/"baseline-results.json")
    sizes = read(base/"sizes.json")
    rows = ledger["rows"]
    cells = {f"{n}/{m}":summarize([r for r in rows if r["scale"]==n and r["mode"]==m])
             for n in SCALES for m in MODES}
    return dict(run=base.name, sizes=sizes, wallSeconds=ledger["seconds"], accountStop=ledger["accountStop"],
        baselines=dict(modules=len(baseline["runs"]), passed=sum(r["ok"] for r in baseline["runs"]),
            matched=sum(r.get("isolation",{}).get("matched",0) for r in baseline["runs"]), seconds=baseline["seconds"]),
        protocol=read(base/"protocol.json"), total=summarize(rows), cells=cells, ratios=ratios(cells),
        preparation=preparation(cells,sizes))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("bases", nargs="+", type=Path)
    args = parser.parse_args()
    write(args.output, dict(units="USD and seconds", rates=RATES, equalReadCap=EQUAL_CACHE,
                            studies=[measure(base) for base in args.bases]))
