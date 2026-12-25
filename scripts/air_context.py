"""Index and read a digest-pinned dependency closure from a local AIR catalog."""
import argparse
import json
from pathlib import Path

from air_edit import walk
from air_policy import PolicyError, checked_read, digest, json_bytes, parse_json, publish, read_limited

MAX_INDEX_BYTES = 2_000_000
MAX_PROFILES = 1024
MAX_QUERY_ROOTS = 32


def rooted(root, path):
    candidate = (root / path).resolve()
    if not candidate.is_relative_to(root.resolve()):
        raise PolicyError("CONTEXT1001", "Catalog path left its authorized root.")
    return candidate


def dependencies(body):
    edges = set()
    for _, node in walk(body):
        if node["op"] == "call_external":
            raise PolicyError("CONTEXT1002", "The index profile requires closed internal dependencies.")
        if node["op"] == "call":
            edges.add(node["function"])
    return sorted(edges)


def read_pair(root, source_name, contract_name, hashes=None):
    source_path = rooted(root, source_name)
    contract_path = rooted(root, contract_name)
    source = checked_read(source_path, hashes["source"]) if hashes else read_limited(source_path)
    contract = checked_read(contract_path, hashes["contract"]) if hashes else read_limited(contract_path)
    doc, sig = parse_json(source), parse_json(contract)
    if doc.get("schemaVersion") != "0.1" or doc.get("references") or doc.get("moduleId") != sig.get("moduleId"):
        raise PolicyError("CONTEXT1002", "Expected a closed AIR 0.1 module and its contract.")
    return doc, sig, source, contract


def create_index(root):
    files = sorted(root.rglob("*.air.json"))
    if not 1 <= len(files) <= MAX_PROFILES:
        raise PolicyError("CONTEXT1001", "Expected a bounded, nonempty catalog.")
    profiles = {}
    for path in files:
        rel = path.relative_to(root).as_posix()
        contract = rel.removesuffix(".air.json") + ".contract.json"
        doc, _, source_bytes, contract_bytes = read_pair(root, rel, contract)
        profile = doc["moduleId"]
        if profile in profiles:
            raise PolicyError("CONTEXT1002", "Profile identifiers must be unique.")
        graph = {fn["id"]: dependencies(fn["body"]) for fn in doc["functions"]}
        if len(graph) != len(doc["functions"]) or any(ref not in graph for refs in graph.values() for ref in refs):
            raise PolicyError("CONTEXT1002", "Unknown or duplicate function in the dependency graph.")
        profiles[profile] = dict(source=rel, contract=contract, hashes=dict(
            source=digest(source_bytes),contract=digest(contract_bytes)), edges=graph)
    return dict(version=1,profiles=profiles)


def read_index(path, expected):
    with path.open("rb") as file:
        raw = file.read(MAX_INDEX_BYTES+1)
    if len(raw)>MAX_INDEX_BYTES or digest(raw)!=expected:
        raise PolicyError("CONTEXT2001", "The index SHA-256 did not match the approved catalog.")
    value = json.loads(raw)
    if value["version"]!=1 or len(value["profiles"])>MAX_PROFILES:
        raise PolicyError("CONTEXT1001", "The catalog version or size is unsupported.")
    return value


def closure(graph, names, follow=True):
    if not names or len(names)>MAX_QUERY_ROOTS or len(set(names))!=len(names):
        raise PolicyError("CONTEXT1001", "Expected distinct context roots.")
    ordered = []
    known = set()
    pending = list(reversed(names))
    while pending:
        name=pending.pop()
        if name in known:
            continue
        if name not in graph:
            raise PolicyError("CONTEXT1002", "Unknown context root or dependency.")
        known.add(name)
        ordered.append(name)
        if follow:
            pending.extend(reversed(graph[name]))
    return ordered


def select(doc, sig, names, graph, follow=True):
    ids=closure(graph,names,follow)
    body={f["id"]:f["body"] for f in doc["functions"]}
    contract={f["id"]:f for f in sig["functions"]}
    return dict(profile=doc["moduleId"], roots=names, entries=[
        dict(signature=contract[fn],body=body[fn],directDependencies=graph[fn]) for fn in ids])


def query(root, index, profile, names, follow=True):
    im=index["profiles"].get(profile)
    if im is None:
        raise PolicyError("CONTEXT1002", "The profile is outside the approved catalog.")
    doc,sig,source,contract=read_pair(root,im["source"],im["contract"],im["hashes"])
    if doc["moduleId"]!=profile:
        raise PolicyError("CONTEXT2001","The indexed identity no longer matches.")
    answer=select(doc,sig,names,im["edges"],follow)
    return answer,dict(paths=[im["source"],im["contract"]],sourceBytes=len(source),contractBytes=len(contract))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("index","query"))
    p.add_argument("catalog",type=Path)
    p.add_argument("--index",type=Path,required=True)
    p.add_argument("--index-sha256")
    p.add_argument("--profile")
    p.add_argument("--read",nargs="+")
    p.add_argument("--without-dependencies",action="store_true")
    a=p.parse_args()
    try:
        if a.action=="index":
            data=json_bytes(create_index(a.catalog))
            publish(a.index,data)
            print(json.dumps(dict(status="ok",sha256=digest(data),bytes=len(data))))
        else:
            index=read_index(a.index,a.index_sha256)
            result,reads=query(a.catalog,index,a.profile,a.read,not a.without_dependencies)
            print(json.dumps(dict(context=result,reads=reads),ensure_ascii=False))
        return 0
    except (OSError,TypeError,ValueError,KeyError,RecursionError) as e:
        print(json.dumps(dict(status="error",code=getattr(e,"code","CONTEXT1001"),message=str(e)[:120])))
        return 2


if __name__=="__main__":
    raise SystemExit(main())
