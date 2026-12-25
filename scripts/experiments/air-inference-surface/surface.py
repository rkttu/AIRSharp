"""Build approved minimal AIR context from the real policy and its reverse references."""
import argparse
import json
from pathlib import Path
import time

from common import read, sha
from corpus import render
from fixture import module
from workspace import query_index


def prepare(base,label,index_hash):
    start=time.perf_counter()
    policy,callers,reports,hashes=query_index(base,label,index_hash)
    if not callers or len(callers)!=len(set(callers)) or not set(callers)<=set(reports):
        raise ValueError("Unresolved reverse references")
    root=module(base,"air","policies",policy)
    example=module(base,"air","consumers",callers[0])
    paths=(root,example)
    for path in paths:
        rel=path.relative_to(base/"source"/"air").as_posix()
        if sha(path)!=hashes.get(rel):
            raise ValueError("The approved source graph is stale")
    provider=read(root)["function"]
    consumer=read(example)["function"]
    context=dict(policy=provider["id"], old=render(provider["body"]),
        policyParameters=[f'{p["id"]}:{p["type"]}' for p in provider["parameters"]],
        callerParameters=[f'{p["id"]}:{p["type"]}' for p in consumer["parameters"]],
        returns=provider["returns"],effects=provider["effects"],failures=provider["failures"],
        direct=len(callers))
    return context,callers,dict(seconds=time.perf_counter()-start,indexBytes=(base/"index.json").stat().st_size,
            sourceBytes=sum(p.stat().st_size for p in paths),
            readPaths=[p.relative_to(base).as_posix() for p in paths])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("--label",required=True)
    parser.add_argument("--approved-sha256",required=True)
    args=parser.parse_args()
    try:
        value,_,reads=prepare(args.source,args.label,args.approved_sha256)
    except (OSError,ValueError,KeyError) as error:
        parser.exit(2,str(error)+"\n")
    print(json.dumps(dict(context=value,reads=reads),ensure_ascii=False))
