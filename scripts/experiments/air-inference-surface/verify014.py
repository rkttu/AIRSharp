"""Check the bounded surface and replay the observed propagation evidence."""
import argparse
from collections import Counter
import json
from pathlib import Path

from common import read, sha, write
from baseline import verify_locks
from mcp_reader import invoke
from study import score
from surface import prepare


def verify(original,artifact,output):
    frozen=verify_locks(original)
    baseline=read(original/"baseline.json")
    prior=read(original/"hidden-targets.json")
    archive_hash=read(artifact/"protocol.json")["baselineSha256"]
    assert sha(original/"baseline.json")==archive_hash
    assert all(sha(original/"baseline"/p/"candidate.dll")==s for p,s in baseline["images"].items())
    checks={}

    def denial(name,func):
        try:
            func()
        except ValueError as e:
            checks[name]=dict(rejected=True,message=str(e))
        else:
            raise AssertionError(name)

    for label in ("Alpine","Rhone","Helvetia"):
        expected={p["id"] for p in prior["profiles"] if p["label"]==label}
        value,callers,_=prepare(original,label,frozen["index"])
        assert set(callers)==expected and not any(id_ in json.dumps(value) for id_ in expected)
        checks[f"scope/{label}"]=dict(relevant=len(callers),disclosedIndividualIds=0)
        for mode in ("cs","air"):
            source=original/"source"/mode
            policy=value["policy"].title()+"(" if mode=="cs" else f'"function": "{value["policy"]}"'
            discovered=json.loads(invoke(source,"search",dict(folder="consumers",literal=policy)))
            assert {Path(path).stem for path in discovered}==expected
            checks[f"tool-search/{label}/{mode}"]=dict(matches=len(discovered))
    denial("wrongDigest",lambda:prepare(original,"Helvetia","0"*64))
    denial("unknownLabel",lambda:prepare(original,"Missing",frozen["index"]))
    denial("pathEscape",lambda:invoke(original/"source"/"cs","read",{"path":"../../hidden-targets.json"}))
    denial("scopeEscape",lambda:invoke(original/"source"/"cs","search",{"folder":"..","literal":"policy"}))
    v,callers,_=prepare(original,"Rhone",frozen["index"])
    outsider=next(p["id"] for p in prior["profiles"] if p["label"]=="Alpine")
    for name,chosen in (("omit",callers[1:]),("overEdit",callers+[outsider])):
        proof={}
        denial(name,lambda:score(original,dict(scale=10,label="Rhone",mode="index"),prior,artifact,
                                  v["policy"],"0",["cash","issued"],chosen,callers,None,proof))
        checks[name].update(missing=proof["missing"],extra=proof["overEdited"])
        assert len(proof["missing"])+len(proof["overEdited"])==1

    counts=Counter()
    accepted=0
    rows=[]
    for trial in read(artifact/"ledger.json")["rows"]:
        if trial["status"]!="passed":
            continue
        accepted+=1
        mode=trial["mode"]
        final=trial["attempts"][-1]
        stage=artifact/"trials"/trial["id"]/f"attempt-{final['number']}"
        lang="cs" if mode=="cs" else "air"
        observed=Counter()
        for entry in read(stage/"module-results.json"):
            id_=entry["profile"]
            candidate=stage/"modules"/id_
            assert sha(candidate/"candidate.dll")==entry["dllSha256"]
            candidate_values=read(candidate/"verification.json")["isolation"]["actual"]
            original_values=read(original/"baseline"/lang/id_/"verification.json")["isolation"]["actual"]
            cases=read(original/"oracle"/"after"/f"{id_}.json")
            archive=read(original/"issued"/f"{id_}.json")
            changes=Counter(c["method"] for c,b,a in zip(cases,original_values,candidate_values,strict=True) if b!=a)
            assert changes["QuoteFinal"] and changes["StatementTotal"]
            assert candidate_values[-len(archive):]==original_values[-len(archive):]
            observed.update(direct=1,indirect=1,archived=len(archive),
                            directBehaviors=changes["QuoteFinal"],indirectBehaviors=changes["StatementTotal"])
        assert observed["direct"]==trial["scale"]
        rows.append(dict(id=trial["id"],**observed))
        counts.update(observed)
    write(output,dict(checks=checks,accepted=accepted,effects=dict(counts),rows=rows,
                      baselineImages=len(baseline["images"]),frozenInputs=len(frozen["inputs"])))
    print(f"{len(checks)} surface checks. Accepted {accepted}. {dict(counts)}")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original",type=Path)
    parser.add_argument("artifact",type=Path)
    parser.add_argument("output",type=Path)
    cfg=parser.parse_args()
    verify(cfg.original.resolve(),cfg.artifact.resolve(),cfg.output)
