"""Compile the full fixed workspace and confirm all baseline projections in WSL."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import time

from fixture import HERE, ROOT, freeze, read, sha, write
from runtime import BUILD, GUEST, ISOLATION, build_and_check, isolated
from workspace import apply, build_index


def checked_module(base,mode,id_,key,stage,expr=None,forward=None):
    after=expr is not None
    version="after" if after else "before"
    start=time.perf_counter()
    source=apply(base,mode,key,id_,expr,forward,stage)
    assembly_seconds=time.perf_counter()-start
    check=build_and_check("cs" if mode=="cs" else "air",source,base/"contracts"/version/f"{id_}.json",
                          read(base/"oracle"/version/f"{id_}.json"),stage/"candidate.dll")
    check.update(linkSeconds=assembly_seconds,profile=id_,mode=mode)
    write(stage/"verification.json",check)
    return check


def baseline_path(base,mode,id_):
    return base/"baseline"/mode/id_


def unchanged(base,mode,id_):
    stage=baseline_path(base,mode,id_)
    image=stage/"candidate.dll"
    if sha(image)!=read(stage/"verification.json")["dllSha256"]:
        raise ValueError("A baseline image changed")
    return isolated(image,read(base/"oracle"/"before"/f"{id_}.json"))


def verify_locks(base):
    manifest=read(base/"inputs.json")
    for name,digest in manifest["inputs"].items():
        if sha(base/name)!=digest:
            raise ValueError(f"Frozen input changed: {name}")
    return manifest


def prepare(base,workers):
    freeze(base)
    sizes=build_index(base)
    fixed=[p for p in base.rglob("*") if p.is_file()]
    tooling=[BUILD,GUEST/"AIRSharp.SandboxRunner.dll",ISOLATION,ROOT/"scripts/air_edit.py",
             ROOT/"specs/013-maintenance-fanout/spec.md",*sorted(HERE.glob("*.py"))]
    sources=list((base/"source").rglob("*.*"))
    sizes.update(modules=len(sources)//2, sourceBytes={
        lang:sum(p.stat().st_size for p in (base/"source"/lang).rglob("*.*")) for lang in ("cs","air")})
    write(base/"inputs.json",dict(index=sha(base/"index.json"),sizes=sizes,
        inputs={p.relative_to(base).as_posix():sha(p) for p in fixed},
        tools={p.relative_to(ROOT).as_posix():sha(p) for p in tooling}))
    profiles=read(base/"hidden-targets.json")["profiles"]
    start=time.perf_counter()
    def run(entry):
        lang,item=entry
        id_,key=item["id"],item["policy"]
        return checked_module(base,lang,id_,key,baseline_path(base,lang,id_))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        rows=list(pool.map(run,((lang,p) for lang in ("cs","air") for p in profiles)))
    failed=[r for r in rows if not r["ok"]]
    result=dict(modules=len(rows),passed=len(rows)-len(failed),seconds=time.perf_counter()-start,
                matched=sum(r.get("isolation",{}).get("matched",0) for r in rows),
                images={f"{r['mode']}/{r['profile']}":r.get("dllSha256") for r in rows})
    write(base/"baseline.json",result)
    verify_locks(base)
    print(result["passed"],result["modules"],result["matched"],flush=True)
    if failed:
        print(failed[0]["profile"],str(failed[0])[:1600],flush=True)
        raise SystemExit(1)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base",type=Path)
    parser.add_argument("--workers",type=int,default=6)
    args=parser.parse_args()
    target=args.base.resolve()
    if not target.is_relative_to(ROOT/"artifacts") or target==ROOT/"artifacts":
        parser.error("Use a fresh artifact path.")
    prepare(target,args.workers)
