"""Verify Codex resumed cumulative usage against this study's own local token events."""
import argparse
import json
import os
from pathlib import Path
from uuid import UUID

from protocol015 import read, write
from measure import FIELDS


def owned_events(directory,thread):
    try:
        identifier=str(UUID(thread))
    except (ValueError,TypeError) as error:
        raise ValueError("Invalid owned session ID") from error
    files=list(directory.rglob(f"*-{identifier}.jsonl"))
    if len(files)!=1:
        raise ValueError(f"Need precisely one own experimental session {identifier}")
    values=[]
    with files[0].open(encoding="utf8") as handle:
        for line in handle:
            row=json.loads(line)
            item=row.get("payload") or {}
            if row.get("type")=="event_msg" and item.get("type")=="token_count" and item.get("info"):
                info=item["info"]
                select=lambda n:{key:info[n].get(key,0) for key in FIELDS}
                values.append((select("total_token_usage"),select("last_token_usage")))
    return values


def verify(artifact,output):
    sessions=Path(os.environ.get("CODEX_HOME") or Path.home()/".codex")/"sessions"
    raw=read(artifact/"ledger.json")
    validation=read(artifact/"control-final"/"resume.json")
    owners=[dict(id="control",turns=[validation["first"],validation["second"]])]+[
        r for r in raw["rows"] if r["arm"]=="R"]
    entries={}
    for row in owners:
        previous={}
        timeline={}
        result=[]
        for turn in row["turns"]:
            if turn["usage"] is None:
                result.append(None)
                continue
            id_=turn["threadId"]
            if id_ not in timeline:
                timeline[id_]=owned_events(sessions,id_)
            raw_usage=turn["usage"]
            delta={key:raw_usage[key]-previous.get(id_,{}).get(key,0) for key in FIELDS}
            if min(delta.values())<0 or (raw_usage,delta) not in timeline[id_]:
                raise ValueError("CLI counter did not match this thread's local total and last token event")
            previous[id_]=raw_usage
            result.append(dict(thread=id_,resumed=bool(turn["requestedResume"]),cliCounter=raw_usage,verifiedDelta=delta))
        entries[row["id"]]=result
    write(output,dict(basis="Numerical token_count totals and last usage for experiment-owned thread IDs only",
                      usageByTrial=entries))
    print(sum(item["resumed"] for row in entries.values() for item in row if item),"resume counters verified")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("artifact",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    verify(a.artifact,a.output)
