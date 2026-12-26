"""Calculate paired success, dispersion, resource costs and request controls."""
import argparse
from collections import Counter
from decimal import Decimal as D
from statistics import mean, quantiles, variance
from pathlib import Path
from design017 import ARMS, ROOT017, read, sha, write

from oracle016 import DOMAINS, SIZES

MILLION = D(1_000_000)


def price(usage, cache):
    read_tokens = D(usage["cached_input_tokens"]) if cache == "observed" else (
        D(usage["input_tokens"]) * D(".90") if cache == "equal90" else D(0))
    write_tokens = D(usage["cache_write_input_tokens"]) if cache == "observed" else D(0)
    regular = D(usage["input_tokens"]) - read_tokens - write_tokens
    return (regular * 2 + read_tokens * D(".10") + write_tokens * D("2.50") + usage["output_tokens"] * 10) / MILLION


def ratio(value, n):
    return float(value / n) if n else None


def stats(values):
    if not values:
        return dict(n=0)
    quartiles = quantiles(values, n=4, method="inclusive") if len(values) > 1 else values * 3
    return dict(n=len(values), mean=mean(values), variance=variance(values) if len(values) > 1 else None,
                min=min(values), q1=quartiles[0], median=quartiles[1], q3=quartiles[2], max=max(values))


def complete(items, final):
    return bool(items and items[-1 if final else 0]["verdict"]["ok"])


def count_tokens(items):
    uses = [attempt["api"].get("usage") for attempt in items]
    if uses and all(use is not None for use in uses):
        return sum(u["input_tokens"] + u["output_tokens"] for u in uses)


def group(pairs):
    totals = {}
    for arm in ARMS:
        assigned = [item["arms"][arm] for item in pairs]
        attempts = [v for rr in assigned for v in rr]
        billed = [r for r in attempts if r["api"].get("usage")]
        final = sum(complete(rr, True) for rr in assigned)
        sums = {key: sum(a["api"]["usage"][key] for a in billed) for key in (
            "input_tokens", "output_tokens", "cached_input_tokens", "cache_write_input_tokens", "reasoning_output_tokens")}
        costs = {c: sum((price(a["api"]["usage"], c) for a in billed), D(0))
                 for c in ("observed", "cold", "equal90")}
        durations = {label: sum(a["api"].get(source, 0) for a in attempts) for label, source in (
            ("request", "seconds"), ("apiQueue", "queueSeconds"), ("generation", "generationSeconds"),
            ("counter", "counterSeconds"))}
        durations["validation"] = sum(a["verdict"]["seconds"] for a in attempts)
        stages = [s for a in attempts for s in a["verdict"]["stages"]]
        attempts_with_generation = sum(a["api"]["sent"] for a in attempts)
        totals[arm] = dict(assigned=len(pairs), first=sum(complete(i, False) for i in assigned), final=final,
            attempts=len(attempts), generated=attempts_with_generation,
            retries=sum(len(i)==2 for i in assigned), usageMissing=attempts_with_generation-len(billed), tokens=sums,
            tokenSum=sums["input_tokens"]+sums["output_tokens"],
            tokensPerAccepted=ratio(sums["input_tokens"]+sums["output_tokens"], final),
            observedCacheReadRatio=ratio(sums["cached_input_tokens"], sums["input_tokens"]),
            estimateUSD={k: float(v) for k,v in costs.items()}, usdPerAccepted={k: ratio(v, final) for k,v in costs.items()},
            seconds=durations, secondsPerAccepted={**{k: ratio(v, final) for k,v in durations.items()},
                "requestAndValidation": ratio(durations["request"]+durations["validation"], final),
                "withAPIQueue": ratio(durations["request"]+durations["validation"]+durations["apiQueue"], final)},
            requestSecondsDistribution=stats([sum(a["api"].get("seconds", 0) for a in row) for row in assigned if row]),
            firstInputTokens=stats([row[0]["api"]["preflight"] for row in assigned if row and "preflight" in row[0]["api"]]),
            validations={key: sum(stage[key] for stage in stages) for key in (
                "checks", "matched", "compiled", "units", "retryUnits", "timeoutUnits", "waitSeconds")},
            failures=dict(Counter(a["verdict"]["reason"] for a in attempts if not a["verdict"]["ok"])),
            finalFailures=dict(Counter(row[-1]["verdict"]["reason"] if row else "not-started" for row in assigned
                                       if not complete(row, True))),
            incomplete=dict(Counter(a["api"].get("reason") or str(a["api"].get("error"))
                                   for a in attempts if a["verdict"].get("reason") == "provider")))
    outcomes = {}
    for final in (False, True):
        both = [pair for pair in pairs if all(complete(pair["arms"][a], final) for a in ARMS)]
        differences = []
        savings = []
        for pair in both:
            cs, air = (count_tokens(pair["arms"][a] if final else pair["arms"][a][:1]) for a in ARMS)
            if cs is not None and air is not None:
                differences.append(cs-air)
                savings.append((cs-air)/cs)
        outcomes["final" if final else "first"] = dict(both=len(both), airLower=sum(v>0 for v in differences),
            csLower=sum(v<0 for v in differences), ties=sum(v==0 for v in differences),
            missing=len(both)-len(differences), deltaCSharpMinusAIR=stats(differences), airRelativeSaving=stats(savings))
    delta = [p["arms"]["cs"][0]["api"]["preflight"] - p["arms"]["air"][0]["api"]["preflight"] for p in pairs
             if all(p["arms"][a] and "preflight" in p["arms"][a][0]["api"] for a in ARMS)]
    return dict(pairs=len(pairs), arms=totals, joint=outcomes, inputTokenDeltaCSharpMinusAIR=stats(delta))


def summarize(root, out):
    ledger = read(root / "live/ledger.json")
    pairs = ledger.pop("pairs")
    assert len(pairs) == len({p["row"]["id"] for p in pairs}) == 72
    ids = [a["api"].get("responseId") for p in pairs for v in p["arms"].values() for a in v if a["api"].get("responseId")]
    assert len(ids) == len(set(ids))
    selection = {"all": pairs}
    for key, values in (("domain", DOMAINS), ("size", SIZES), ("repeat", (1, 2))):
        for v in values:
            selection[f"{key}:{v}"] = [p for p in pairs if p["row"][key] == v]
    for domain in DOMAINS:
        for size in SIZES:
            selection[f"{domain}:{size}"] = [p for p in pairs if p["row"]["domain"] == domain and p["row"]["size"] == size]
    hashes = {p.relative_to(root).as_posix(): sha(p) for p in sorted(root.rglob("*")) if p.is_file()}
    write(out / "evidence-sha256.json", hashes)
    write(out / "results.json", dict(run=ledger, assurance=read(root / "offline/controls.json"),
          inputBytes=read(root / "frozen/inputs.json"), distinctProviderIds=len(ids), files=len(hashes),
          groups={k: group(v) for k,v in selection.items()}, pairs=pairs))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--root", type=Path, default=ROOT017)
    args = parser.parse_args()
    summarize(args.root, args.output)
