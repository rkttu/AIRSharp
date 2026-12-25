"""Confirm observed propagation, immutable history and hashes in the recorded run."""
import argparse
from collections import Counter
from pathlib import Path

from baseline import verify_locks
from fixture import read, sha, write


def audit(base,output):
    lock=verify_locks(base)
    baseline=read(base/"baseline.json")
    for key,stamp in baseline["images"].items():
        if sha(base/"baseline"/key/"candidate.dll")!=stamp:
            raise ValueError("A baseline DLL no longer matches")
    totals=Counter()
    ledger=read(base/"ledger.json")
    rows=[]
    for trial in ledger["rows"]:
        if trial["status"]!="passed":
            continue
        accepted=trial["attempts"][-1]
        stage=base/"trials"/trial["id"]/f"attempt-{accepted['number']}"
        lang="cs" if trial["mode"]=="cs" else "air"
        changed=Counter()
        for module in read(stage/"module-results.json"):
            id_=module["profile"]
            before=base/"baseline"/lang/id_
            after=stage/"modules"/id_
            if sha(after/"candidate.dll")!=module["dllSha256"]:
                raise ValueError("A candidate DLL no longer matches")
            original=read(before/"verification.json")["isolation"]["actual"]
            result=read(after/"verification.json")["isolation"]["actual"]
            oracle=read(base/"oracle"/"after"/f"{id_}.json")
            archive=read(base/"issued"/f"{id_}.json")
            counts=Counter(c["method"] for a,b,c in zip(original,result,oracle,strict=True) if a!=b)
            if counts["QuoteFinal"]==0 or counts["StatementTotal"]==0:
                raise ValueError("The changed consumer and its unchanged output must both behave differently")
            if result[-len(archive):]!=original[-len(archive):]:
                raise ValueError("Issued snapshots changed")
            changed.update(consumerModules=1,observedIndirectModules=1,issuedRows=len(archive),
                           changedConsumerResults=counts["QuoteFinal"],changedOutputResults=counts["StatementTotal"])
        totals.update(changed)
        rows.append(dict(trial=trial["id"],**changed))
    write(output,dict(frozenInputs=len(lock["inputs"]),frozenBaselineImages=len(baseline["images"]),
                      totals=dict(totals),trials=rows))
    print(dict(totals))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    audit(args.base,args.output)
