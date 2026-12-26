"""Bind approved callers and replay both concrete states in WSL isolation."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import json
import time

from design016 import ARGS, SHARD, STEPS, argument, lower, read, sha, write
from runtime import compile_module, isolated
import air_edit


def decode(output):
    document = air_edit.parse_json(output.encode("utf8"))
    if type(document) is not dict or set(document) != {"commands"} or type(document["commands"]) is not list:
        raise ValueError("command-shape")
    commands = document["commands"]
    if len(commands) != len(STEPS):
        raise ValueError("command-count")
    for i, command in enumerate(commands):
        if type(command) is not dict or set(command) != {"id", "implementation", "forward"}:
            raise ValueError("command-shape-or-model-scope")
        if command["id"] != STEPS[i] or command["forward"] != (list(ARGS[2:]) if i == 0 else []):
            raise ValueError("command-order-or-forward")
        if type(command["implementation"]) is not str:
            raise ValueError("implementation-type")
    return commands


def bind(raw, contract, scope, allowed, expression, stage):
    if (not scope or type(scope) is not list or len(scope) != len(allowed)
            or sorted(scope) != sorted(allowed) or len(set(scope)) != len(scope)):
        raise ValueError("authorization-scope")
    doc = air_edit.parse_json(raw)
    known = {fn["id"]: fn for fn in doc["functions"]}
    callers = {key for key, fn in known.items() if fn["body"].get("function") == "legacy"
               and key.startswith("reader")}
    if stage == 1 and callers != set(allowed):
        raise ValueError("call-graph-mismatch")
    commands = [dict(op="ReplaceFunction", function="policy", body=expression)]
    if stage == 1:
        for key in scope:
            before = known[key]["body"]
            after = dict(before, function="policy", args=deepcopy(before["args"]))
            after["args"][2:2] = [argument("flag")]
            commands.append(dict(op="ReplaceExpression", function=key, node=before["id"], expression=after))
    selectors = [dict((k, command[k]) for k in air_edit.scope(command)) for command in commands]
    approved = air_edit.authorize(raw, contract, selectors)
    candidate, emitted_contract = air_edit.transform(raw, contract, {"operations": commands}, approved)
    if contract != emitted_contract:
        raise ValueError("public-contract-change")
    for prior, result in zip(doc["functions"], candidate["functions"], strict=True):
        is_target = prior["id"] == "policy" or (stage == 1 and prior["id"] in scope)
        comparison = dict(result, body=prior["body"]) if is_target else result
        if prior != comparison:
            raise ValueError("unauthorized-function-change")
    return candidate, approved


def check(source, contract, cases, output):
    build = compile_module("air", source, contract, output)
    result = dict(build=build, ok=False, planned=len(cases), matched=0, categories={}, executions=[])
    if build["exit"] != 0:
        return result
    result["dllSha256"] = sha(output)
    for start in range(0, len(cases), 90):
        group = cases[start:start + 90]
        proof = isolated(output, group)
        result["executions"].append(dict(count=proof["count"], matched=proof["matched"],
            call={k: v for k, v in proof["call"].items() if k != "stdout"},
            actual=proof["actual"], differences=proof["differences"]))
        for case, actual in zip(group, proof["actual"], strict=True):
            counts = result["categories"].setdefault(case["category"], dict(cases=0, matched=0))
            counts["cases"] += 1
            counts["matched"] += actual == case["expected"] and proof["call"]["exit"] == 0
        result["matched"] += proof["matched"]
    result["ok"] = result["matched"] == len(cases) and all(p["call"]["exit"] == 0 for p in result["executions"])
    return result


def shards(row):
    return [Path(row["domain"]) / f"n{row['size']}" / f"s{s}"
            for s in range((row["size"] + SHARD - 1) // SHARD)]


def oracle(frozen, path, row, stage):
    return read(frozen / "hidden" / path / f"t{row['task']}-stage{stage}.json")


def adjudicate(frozen, row, output, target, builder):
    start = time.perf_counter()
    receipt = dict(ok=False, stages=[])
    try:
        commands = decode(output)
        expressions = [lower(command["implementation"]) for command in commands]
        paths = shards(row)
        prior = {}
        for stage, expr in enumerate(expressions, 1):
            def run(path):
                original = frozen / "source" / path
                contract = original / "contract.json"
                scope = read(original / "scope.json")
                previous = original / "initial.air.json" if stage == 1 else prior[path][0]
                folder = target / f"stage-{stage}" / path
                candidate_file = folder / "candidate.air.json"
                raw = previous.read_bytes()
                origin_hash = sha256(raw).hexdigest()
                if stage == 2 and origin_hash != prior[path][1]:
                    raise ValueError("unverified-intermediate-sha")
                end, approved = bind(raw, contract.read_bytes(), scope, scope, expr, stage)
                write(candidate_file, end)
                write(folder / "approval.json", approved)
                checks = check(candidate_file, contract, oracle(frozen, path, row, stage), folder / "candidate.dll")
                output_sha = sha(candidate_file)
                write(folder / "verification.json", dict(checks, sourceSha256=origin_hash, airSha256=output_sha))
                return candidate_file, output_sha, checks

            verdicts = list(builder.map(run, paths))
            prior = {p: v[:2] for p, v in zip(paths, verdicts, strict=True)}
            parts = [v[2] for v in verdicts]
            outcomes = [execution for p in parts for execution in p["executions"]]
            reason = ("build" if any(p["build"]["exit"] for p in parts) else
                      "isolation" if any(p["call"]["exit"] for p in outcomes) else
                      "oracle" if any(not p["ok"] for p in parts) else None)
            mismatches = [diff for p in outcomes for diff in p["differences"]]
            elapsed = sum(p["build"]["seconds"] for p in parts)
            elapsed += sum(p["call"]["seconds"] for p in outcomes)
            receipt["stages"].append(dict(stage=stage, ok=reason is None, reason=reason,
                matched=sum(p["matched"] for p in parts), cases=sum(p["planned"] for p in parts),
                built=sum("dllSha256" in p for p in parts), checkProcessSeconds=elapsed,
                mismatchCategories=sorted({d["category"] for d in mismatches})))
            if reason is not None:
                raise ValueError(reason)
        receipt["ok"] = True
    except (ValueError, KeyError, OSError, TypeError) as exc:
        receipt["reason"] = str(exc)[:180]
    receipt["seconds"] = time.perf_counter() - start
    write(target / "adjudication.json", receipt)
    return receipt


def baseline(frozen, dest, builder):
    rows = [dict(domain=d, size=n, task=1) for d in ("inventory", "approval", "sla") for n in (1, 10, 100)]

    def run(record):
        row, path = record
        source = frozen / "source" / path
        cases = oracle(frozen, path, row, 0)
        folder = dest / path
        proof = check(source / "initial.air.json", source / "contract.json", cases, folder / "initial.dll")
        write(folder / "verification.json", proof)
        return dict(path=path.as_posix(), ok=proof["ok"], matched=proof["matched"], planned=proof["planned"])

    results = list(builder.map(run, ((row, path) for row in rows for path in shards(row))))
    write(dest / "baseline.json", results)
    return results
