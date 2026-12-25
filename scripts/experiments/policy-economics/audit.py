"""Independently reconcile the 008 annotated ledger and isolate the cache gap."""
from decimal import Decimal
from pathlib import Path
import hashlib
import json
import statistics

ROOT = Path(__file__).resolve().parents[3]
INPUT = ROOT / "docs/evidence/library-economics008/annotated-summary.json"
OUTPUT = ROOT / "docs/evidence/policy-economics010/audit.json"
I, C, W, O, R = ("input_tokens", "cached_input_tokens", "cache_write_input_tokens", "output_tokens", "reasoning_output_tokens")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def cost(usage, cached=None, output_rate=10):
    i,c,w,o = (usage[k] for k in (I,C,W,O))
    c = c if cached is None else cached
    return (Decimal(i-c-w)*2+Decimal(c)/10+Decimal(w)*Decimal("2.5")+Decimal(o)*output_rate)/10**6


def main():
    archived = read(INPUT)
    records = []
    for row in archived["rows"]:
        for stage in ("new","edit"):
            for attempt in row[stage]["attempts"]:
                model = attempt["inference"]
                path = ROOT / attempt["path"]
                events = [event["usage"] for event in read(path/"session-events.json") if event["type"]=="turn.completed"]
                raw = (path/"prompt.txt").read_bytes()
                response = (path/"response.txt").read_bytes()
                assert len(events)==1 and events[0]==model["usage"]
                assert sha(raw)==model["promptSha256"] and sha(response)==model["responseSha256"]
                u = model["usage"]
                assert all(type(u.get(key)) is int and u[key]>=0 for key in (I,C,W,O,R))
                assert u[I]>=u[C]+u[W] and u[O]>=u[R]
                records.append(dict(id=row["id"],arm=row["arm"],task=row["task"],stage=stage,
                    passed=attempt["verification"]["passed"],usage=u,toolCalls=len(model["unexpectedTools"]),
                    inferenceSeconds=model["seconds"],verificationSeconds=attempt["verification"]["seconds"],
                    observedUsd=float(cost(u)),promptBytes=len(raw),responseBytes=len(response)))
    assert len(records)==51 and not any(row["toolCalls"] for row in records)
    arms = {}
    for arm in ("B","E"):
        rows = [r for r in records if r["arm"]==arm and r["stage"]=="edit"]
        assert len(rows)==5 and all(r["passed"] for r in rows)
        usage = {name:sum(r["usage"][name] for r in rows) for name in (I,C,W,O,R)}
        arms[arm] = dict(usage=usage,uncached=usage[I]-usage[C]-usage[W], inputAndOutput=usage[I]+usage[O],
            promptMean=statistics.mean(r["promptBytes"] for r in rows),
            responseMean=statistics.mean(r["responseBytes"] for r in rows),
            inferenceMean=statistics.mean(r["inferenceSeconds"] for r in rows),
            verificationMean=statistics.mean(r["verificationSeconds"] for r in rows),
            observed=float(cost(usage)/5), noCache=float(cost(usage,0)/5),
            sameCache=float(cost(usage,5*23040)/5),
            doubleOutput=float(cost(usage,output_rate=20)/5),
            pairedWithoutBlock5=float(sum(cost(r["usage"]) for r in rows if not r["id"].startswith("05"))/4),
            perAttemptRange=[min(r["observedUsd"] for r in rows),max(r["observedUsd"] for r in rows)],
            perAttemptStdev=statistics.stdev(r["observedUsd"] for r in rows))
        expected=archived["perArm"][arm]["edit"]["estimatedTokenCostPerAccepted"]["api-standard"]
        assert abs(arms[arm]["observed"]-expected) < 1e-12
    b,e=arms["B"],arms["E"]
    result=dict(originalLedgerSha256=sha(INPUT.read_bytes()),eventsReconciled=len(records),originalPricing=archived["costScenariosPerMillion"],
        edit=arms, ratios={k:e[k]/b[k] for k in ("observed","noCache","sameCache","doubleOutput","pairedWithoutBlock5")},
        cacheGapUsdPerEAcceptance=(e["observed"]-e["sameCache"]),records=records)
    OUTPUT.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")
    print(json.dumps(dict(edit=arms, ratios=result["ratios"],cacheGap=result["cacheGapUsdPerEAcceptance"]),indent=2))


if __name__=="__main__":
    main()
