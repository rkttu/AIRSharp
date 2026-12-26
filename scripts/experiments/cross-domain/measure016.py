"""Summarize the locked experiment including unstarted and rejected assignments."""
from collections import Counter
from decimal import Decimal
from pathlib import Path
from statistics import median, quantiles
import argparse

from design016 import DOMAINS, SIZES, read, sha, write
from study016 import ARTIFACT, REFERENCE, verify_lock

ARMS = ("codex", "api")
MILLION = Decimal(1_000_000)


def measure(attempt):
    receipt = attempt["inference"]
    usage = receipt.get("usage")
    status = attempt["validation"]
    stages = status["stages"]
    return dict(accepted=status["ok"], reason=status.get("reason"),
        providerError=receipt.get("error"), stageReasons=[r["reason"] for r in stages if r["reason"]],
        checks=sum(s["cases"] for s in stages), matched=sum(s["matched"] for s in stages),
        buildShards=sum(s["built"] for s in stages), checkProcessSeconds=sum(s["checkProcessSeconds"] for s in stages),
        validationSeconds=status["seconds"], queueSeconds=attempt["transportQueueSeconds"],
        inferenceSeconds=receipt.get("apiSeconds", receipt.get("seconds", 0)),
        generationSeconds=receipt.get("generationSeconds"), preflightSeconds=receipt.get("countSeconds"),
        input=usage["input_tokens"] if usage else None, output=usage["output_tokens"] if usage else None,
        cached=usage["cached_input_tokens"] if usage else None,
        write=usage.get("cache_write_input_tokens") if usage else None,
        reasoning=usage.get("reasoning_output_tokens") if usage else None)


def price(attempt, policy):
    incoming, outgoing = attempt["input"], attempt["output"]
    if incoming is None:
        return Decimal(0)
    if policy == "observed":
        hit = Decimal(attempt["cached"])
        written = attempt["write"] or 0
    else:
        hit = Decimal(incoming) * (Decimal("0.90") if policy == "same90" else 0)
        written = 0
    return ((incoming - hit - written) * 2 + hit * Decimal(".10") + written * Decimal("2.50")
            + outgoing * 10) / MILLION


def rounded(value):
    return round(float(value), 8) if value is not None else None


def per(value, count):
    return rounded(value / count) if count else None


def spread(samples):
    if not samples:
        return None
    bounds = quantiles(samples, n=4, method="inclusive") if len(samples) > 1 else samples * 3
    return dict(n=len(samples), min=rounded(min(samples)), q1=rounded(bounds[0]),
                median=rounded(median(samples)), q3=rounded(bounds[2]), max=rounded(max(samples)))


def accepted(items, final):
    return bool(items and items[-1 if final else 0]["accepted"])


def all_tokens(items):
    if not items or any(a["input"] is None for a in items):
        return None
    return sum(a["input"] + a["output"] for a in items)


def group(pairs):
    results = {}
    for arm in ARMS:
        assignments = [r["arms"][arm] for r in pairs]
        attempts = [a for r in assignments for a in r]
        observed = [a for a in attempts if a["input"] is not None]
        first = sum(accepted(a, False) for a in assignments)
        final = sum(accepted(a, True) for a in assignments)
        totals = {k: sum(a[k] or 0 for a in observed) for k in ("input", "output", "cached", "write", "reasoning")}
        inference = sum(a["inferenceSeconds"] for a in attempts)
        review = sum(a["validationSeconds"] for a in attempts)
        queue = sum(a["queueSeconds"] for a in attempts)
        prices = {p: sum((price(a, p) for a in observed), Decimal(0))
                  for p in ("observed", "cold", "same90")}
        results[arm] = dict(first=first, final=final, assigned=len(pairs), notStarted=sum(not a for a in assignments),
            attempts=len(attempts), retries=sum(len(a) == 2 for a in assignments), usageMissing=len(attempts)-len(observed),
            cacheWriteObserved=sum(a["write"] is not None for a in observed),
            reasoningObserved=sum(a["reasoning"] is not None for a in observed),
            tokens=totals, totalTokens=totals["input"]+totals["output"],
            perAcceptedTokens=per(totals["input"]+totals["output"], final),
            observedCacheReadRatio=per(totals["cached"], totals["input"]),
            totalPriceUSD={p: rounded(v) for p, v in prices.items()},
            perAcceptedUSD={p: per(v, final) for p, v in prices.items()},
            inferenceSeconds=rounded(inference), validationSeconds=rounded(review), transportQueueSeconds=rounded(queue),
            perAcceptedInferenceSeconds=per(inference, final),
            perAcceptedInferenceAndValidationSeconds=per(inference+review, final),
            perAcceptedIncludingTransportQueueSeconds=per(inference+review+queue, final),
            inferenceSecondsDistribution=spread([sum(a["inferenceSeconds"] for a in r) for r in assignments if r]),
            cases=sum(a["checks"] for a in attempts), matched=sum(a["matched"] for a in attempts),
            builds=sum(a["buildShards"] for a in attempts),
            failed=Counter(a["reason"] for a in attempts if not a["accepted"]),
            providerErrors=Counter(str(a["providerError"]) for a in attempts if a["providerError"] is not None))
    joint = {}
    for final in (False, True):
        comparisons = []
        for row in pairs:
            api, codex = (row["arms"][a] for a in ("api", "codex"))
            api_tokens = all_tokens(api if final else api[:1])
            codex_tokens = all_tokens(codex if final else codex[:1])
            comparisons.append(dict(id=row["row"]["id"],
                both=accepted(api, final) and accepted(codex, final),
                apiTokens=api_tokens, codexTokens=codex_tokens,
                saving=rounded(1 - api_tokens / codex_tokens) if api_tokens is not None and codex_tokens else None))
        both = [r for r in comparisons if r["both"]]
        savings = [r["saving"] for r in both if r["saving"] is not None]
        joint["final" if final else "first"] = dict(both=len(both),
            bothAndAPIFewer=sum(v > 0 for v in savings),
            equal=sum(v == 0 for v in savings), bothAndCodexFewer=sum(v < 0 for v in savings),
            bothMissingUsage=len(both)-len(savings), relativeSaving=spread(savings))
    return dict(arms=results, joint=joint, pairs=len(pairs))


def summarize(root, destination):
    frozen = root / "frozen"
    live = root / "live"
    verify_lock(frozen, read(REFERENCE)["frozenSHA256"])
    ledger = read(live / "ledger.json")
    pairs = [dict(row=r["row"], arms={arm: [measure(a) for a in r["arms"][arm]] for arm in ARMS})
             for r in ledger["pairs"]]
    assert len(pairs) == len(read(frozen / "schedule.json")) == 72
    assert len({pair["row"]["id"] for pair in pairs}) == 72
    categories = {"all": pairs}
    for field, values in (("domain", DOMAINS), ("size", SIZES), ("repeat", (1, 2))):
        for value in values:
            categories[f"{field}:{value}"] = [p for p in pairs if p["row"][field] == value]
    for domain in DOMAINS:
        for size in SIZES:
            categories[f"{domain}:{size}"] = [p for p in pairs
                  if (p["row"]["domain"], p["row"]["size"]) == (domain, size)]
    files = [p for p in sorted(root.rglob("*")) if p.is_file() and p.suffix not in (".tmp", ".pyc")]
    write(destination / "evidence-sha256.json", {p.relative_to(root).as_posix(): sha(p) for p in files})
    write(destination / "results.json", dict(ledgerSHA256=sha(live / "ledger.json"), groups={
        name: group(items) for name, items in categories.items()}, lastStates=ledger["journal"],
        incomplete=dict(codex=ledger["accountHalt"], api=ledger["apiHalt"]),
        totalWallSeconds=ledger["seconds"], baseline=ledger["baseline"], evidenceFiles=len(files), pairs=pairs))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--root", type=Path, default=ARTIFACT)
    args = parser.parse_args()
    summarize(args.root, args.destination)
