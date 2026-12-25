"""Summarize success, fan-out and per-accepted cost from all actual attempts."""
import argparse
import math
from pathlib import Path

from fixture import MODES, SIZES, read, write
from measure import EQUAL_CACHE, RATES, describe, divide, ratios, summarize


def cell(rows):
    base=summarize(rows)
    attempts=[a for r in rows for a in r["attempts"]]
    passed=base["passed"]
    fields=("requestedDirect","compiled","approved","archived","policyEdits","directChanged","indirectAffected")
    seconds=("linkSeconds","compileSeconds","isolationSeconds","regressionSeconds","verificationWallSeconds")
    base.update(
        applications={key:sum(a.get(key,0) for a in attempts) for key in fields},
        stages={key:divide(sum(a.get(key,0) for a in attempts),passed) for key in seconds},
        retrievalPerAccepted=divide(sum(a.get("retrieval",{}).get("seconds",0) for a in attempts),passed),
        inferencePerAccepted=divide(sum(t["seconds"] for a in attempts for t in a["inferences"]),passed),
        secWithQueuePerAccepted=divide(sum(r["secondsWithQueue"] for r in rows),passed),
        queueSeconds=describe([r["queueSeconds"] for r in rows if r["attempts"]]),
        scopeChecked=sum("requestedDirect" in a for a in attempts),
        missing=sum(len(a.get("missing",[])) for a in attempts),
        extra=sum(len(a.get("overEdited",[])) for a in attempts))
    return base


def breaks_even(cells,preparation):
    result={}
    for n in SIZES:
        index=cells[f"{n}/index"]
        for compare in ("cs","air"):
            prior=cells[f"{n}/{compare}"]
            since={}
            if not index["passed"] or not prior["passed"]:
                continue
            for scenario,baseline in prior["costsPerAccepted"].items():
                improved=index["costsPerAccepted"][scenario]
                if baseline is None or improved is None:
                    continue
                saved=baseline-improved
                since[scenario]=dict(delta=improved-baseline,edits={
                    hourly:math.ceil(preparation*hourly/3600/saved) if saved>0 else None
                    for hourly in (30,60,120)})
            saved_time=prior["secPerAccepted"]-index["secPerAccepted"]
            saved_lookup=prior["retrievalSeconds"]["mean"]-index["retrievalSeconds"]["mean"]
            result[f"{n}/{compare}"]=dict(allSecondsSaved=saved_time,lookupSecondsSaved=saved_lookup,
                editsTime=math.ceil(preparation/saved_time) if saved_time>0 else None,
                editsLookup=math.ceil(preparation/saved_lookup) if saved_lookup>0 else None,estimates=since)
    return result


def measure(base):
    ledger=read(base/"ledger.json")
    rows=ledger["rows"]
    sizes=read(base/"inputs.json")["sizes"]
    cells={f"{n}/{mode}":cell([r for r in rows if r["scale"]==n and r["mode"]==mode])
           for n in SIZES for mode in MODES}
    return dict(wallSeconds=ledger["seconds"],accountStop=ledger["accountStop"],sizes=sizes,
                rates=RATES,equalCache=EQUAL_CACHE,baseline=read(base/"baseline.json"),total=cell(rows),
                cells=cells,growth=ratios(cells),breaksEven=breaks_even(cells,sizes["seconds"]))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("base",type=Path)
    cli.add_argument("output",type=Path)
    args=cli.parse_args()
    write(args.output,measure(args.base))
