"""Aggregate actual CLI usage, paired controls, timing and known costs."""
import argparse
import math
from pathlib import Path

from common import MODES, read, write
from fixture import SIZES
from measure import EQUAL_CACHE, RATES, cost, describe, divide
from stats import breaks_even, cell, ratios


def aggregate(rows):
    result=cell(rows)
    attempts=[a for row in rows for a in row["attempts"]]
    streams=[t for a in attempts for t in a["inferences"]]
    pass_count=result["passed"]
    stage=lambda n:divide(sum(t.get(n,0) for t in streams),pass_count)
    annotation=dict(toolCalls=sum(t["toolCalls"] for t in streams),
        toolOutputBytes=sum(t["toolOutputBytes"] for t in streams),
        toolSecondsPerAccepted=stage("toolSeconds"),
        workspaceSetupSecondsPerAccepted=stage("workspaceSetupSeconds"),
        inputBytes=describe([t["promptBytes"] for t in streams]),
        sharedSchemaBytes=describe([t["schemaBytes"] for t in streams]),
        commonRequirementBytes=describe([a["commonRequirementBytes"] for a in attempts if "commonRequirementBytes" in a]),
        instructionsBytes=describe([a["instructionBytes"] for a in attempts if "instructionBytes" in a]),
        preparedContextBytes=describe([a["contextBytes"] for a in attempts if "contextBytes" in a]),
        contextPreparationSecondsPerAccepted=divide(sum(a.get("contextPreparationSeconds",0) for a in attempts),pass_count))
    result.update(surface=annotation)
    result["retrievalPerAccepted"]=divide(sum(a.get("retrieval",{}).get("totalSeconds",0) for a in attempts),pass_count)
    result["instructionsBytes"]=sum(a.get("instructionBytes",0) for a in attempts)
    if all(t["usage"] is not None for t in streams):
        usage=[t["usage"] for t in streams]
        # An identical cache fraction on total observed input is an additional sensitivity assumption.
        cache_rate=0.90
        charge=sum(t["input_tokens"]*((1-cache_rate)*RATES[0]+cache_rate*RATES[1])
                   +t["output_tokens"]*RATES[3] for t in usage)/1_000_000
        result["uniformCache90PerAccepted"]=divide(charge,pass_count)
    else:
        result["uniformCache90PerAccepted"]=None
    return result


def control_summary(path):
    entries=read(path/"controls.json")
    valid=[row for row in entries if row["ok"] and row["turn"]["usage"]]
    groups={}
    for mode in ("general","specialized"):
        group=[row["turn"] for row in valid if row["mode"]==mode]
        groups[mode]=dict(assigned=3,completed=len(group),
            inputTokens=describe([t["usage"]["input_tokens"] for t in group]),
            outputTokens=describe([t["usage"]["output_tokens"] for t in group]),
            cachedTokens=describe([t["usage"]["cached_input_tokens"] for t in group]),
            seconds=describe([t["seconds"] for t in group]),
            costs={kind:describe([cost(t["usage"],kind) for t in group]) for kind in ("observed","cold","equal")})
    pairs={}
    for row in valid:
        pairs.setdefault(row["repeat"],{})[row["mode"]]=row["turn"]["usage"]["input_tokens"]
    deltas=[pair["general"]-pair["specialized"] for pair in pairs.values() if len(pair)==2]
    return dict(groups=groups,inputDifference=describe(deltas),probe=read(path/"native-probe.json"))


def summarize(artifact):
    ledger=read(artifact/"ledger.json")
    protocol=read(artifact/"protocol.json")
    rows=ledger["rows"]
    cells={f"{size}/{mode}":aggregate([row for row in rows if row["scale"]==size and row["mode"]==mode])
           for size in SIZES for mode in MODES}
    all_modes={mode:aggregate([r for r in rows if r["mode"]==mode]) for mode in MODES}
    prep=protocol["reusedIndexPreparationSeconds"]
    estimates=breaks_even(cells,prep)
    for key,item in estimates.items():
        scale,mode=key.split("/")
        baseline,special=cells[f"{scale}/{mode}"],cells[f"{scale}/index"]
        for rate,comparison in item["estimates"].items():
            saving=-comparison["delta"]
            comparison["editsPer100Dollars"]=math.ceil(100/saving) if saving>0 else None
        uniform=(baseline["uniformCache90PerAccepted"],special["uniformCache90PerAccepted"])
        if None not in uniform:
            saving=uniform[0]-uniform[1]
            item["uniformCache90"]=dict(saving=saving,
                    editsPer100Dollars=math.ceil(100/saving) if saving>0 else None)
    provisional=artifact/"control-mcp"
    host=artifact/"host-bound"
    supplemental=None
    if (host/"ledger.json").exists():
        ledger2=read(host/"ledger.json")
        control=read(host/"control"/"controls.json")
        rows2=ledger2["rows"]
        supplemental=dict(total=aggregate(rows2),wallSeconds=ledger2["seconds"],accountStop=ledger2["accountStop"],
            controls=dict(completed=sum(r["ok"] for r in control),
                inputTokens=describe([r["turn"]["usage"]["input_tokens"] for r in control if r["ok"] and r["turn"]["usage"]])),
            cells={str(size):aggregate([r for r in rows2 if r["scale"]==size]) for size in SIZES})
    return dict(wallSeconds=ledger["seconds"],accountStop=ledger["accountStop"],rates=RATES,equalCache=EQUAL_CACHE,
         total=aggregate(rows),arms=all_modes,cells=cells,growth=ratios(cells),breaksEven=estimates,
         controls=dict(shell=control_summary(artifact/"control"),
             mcpDefault=control_summary(provisional) if provisional.exists() else None,
             mcpReadOnly=control_summary(artifact/"control-readonly")),hostBoundSupplement=supplemental)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    write(args.output,summarize(args.artifact))
