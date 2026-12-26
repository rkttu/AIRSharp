"""Apply two bounded source edits and compare both CLR languages to the same oracle."""
import base64
from hashlib import sha256
from pathlib import Path
from threading import BoundedSemaphore
import json
import time
from uuid import uuid4

from design017 import HERE, ROOT016, read, sha, write
from design016 import ARGS, lower
from gate016 import bind, decode, oracle, shards
from corpus import csharp, render
from runtime import GUEST, ISOLATION, compile_module, run, wsl

GUEST_SLOTS = BoundedSemaphore(3)
GUARD = HERE / "Guard/bin/Release/net10.0/Guard.dll"


def replace_once(source, before, after):
    if source.count(before) != 1:
        raise ValueError("C# approved target is missing or duplicated")
    return source.replace(before, after, 1)


def csharp_edit(source, doc, scope, expression, stage, prior_expression=None):
    funcs = {f["id"]: f for f in doc["functions"]}
    names = {key: value["name"] for key, value in funcs.items()}
    arguments = "int a, int b, bool flag, bool issued"
    header = f"    public static int Policy({arguments}) => "
    before = render(funcs["policy"]["body"], names) if stage == 1 else f"({prior_expression})"
    updated = replace_once(source, header + before + ";", header + f"({expression});")
    if stage == 1:
        approved = {key for key, f in funcs.items() if key.startswith("reader") and f["body"]["function"] == "legacy"}
        if len(set(scope)) != len(scope) or not scope or set(scope) != approved:
            raise ValueError("C# authorization scope mismatch")
        for key in scope:
            fn = funcs[key]
            header = f"    public static int {fn['name']}({arguments}) => "
            old = render(fn["body"], names)
            terms = [render(arg, names) for arg in fn["body"]["args"]]
            terms.insert(2, "flag")
            updated = replace_once(updated, header + old + ";", header + f"Policy({', '.join(terms)});")
    return updated


def isolated_batch(module, cases):
    payload = [{key: row[key] for key in ("method", "args")} for row in cases]
    encoded = base64.b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode()
    executions = []
    eligible_at = time.perf_counter()
    with GUEST_SLOTS:
        waiting = time.perf_counter() - eligible_at
        for _ in range(2):
            unit = f"airsharp-study-{uuid4().hex}.service"
            call = run(["wsl.exe", "-d", "Ubuntu", "--exec", "/usr/bin/env", "AIRSHARP_ISOLATION_UNIT=" + unit,
                        "/bin/bash", wsl(ISOLATION), wsl(GUEST), wsl(module), "batch", encoded])
            actual = None
            if call["exit"] == 0:
                try:
                    raw = json.loads(call["stdout"])
                    if type(raw) is list and len(raw) == len(cases):
                        actual = raw
                except ValueError:
                    pass
            evidence = dict(unit=unit, exit=call["exit"], seconds=call["seconds"], stderr=call["stderr"])
            executions.append(evidence)
            if actual is not None:
                diffs = [dict(row, actual=value) for row, value in zip(cases, actual, strict=True)
                         if row["expected"] != value]
                return dict(checks=len(cases), matched=len(cases)-len(diffs), actual=actual,
                            reason="oracle" if diffs else None, differences=diffs, runs=executions, waiting=waiting)
            journal = run(["wsl.exe", "-d", "Ubuntu", "--exec", "/usr/bin/journalctl", "--user", "--unit",
                           unit, "--output=cat", "--no-pager", "--lines=20"])
            evidence.update(journal=journal, classification="timeout" if (
                "timeout" in journal["stdout"] or "time limit" in journal["stdout"]) else "exit-or-result",
                malformedOutput=call["stdout"][:180] if not call["exit"] else None)
        return dict(checks=len(cases), matched=0, reason="isolation", differences=[], runs=executions, waiting=waiting)


def check(arm, source, contract, cases, module):
    build = compile_module(arm, source, contract, module)
    if build["exit"]:
        return dict(reason="build", build=build, checks=len(cases), matched=0, batches=[])
    batches = [isolated_batch(module, cases[i:i + 90]) for i in range(0, len(cases), 90)]
    reasons = {b["reason"] for b in batches}
    return dict(reason="oracle" if "oracle" in reasons else "isolation" if "isolation" in reasons else None,
                dllSHA256=sha(module), build=build, checks=len(cases), matched=sum(b["matched"] for b in batches),
                batches=batches)


def score(row, arm, response, target, builder):
    begin = time.perf_counter()
    receipt = dict(ok=False, stages=[])
    try:
        commands = decode(response)
        expressions = [command["implementation"] for command in commands]
        lowered = [lower(e) for e in expressions] if arm == "air" else None
        if arm == "cs":
            files = [target / f"proposed-{i}.txt" for i in (1, 2)]
            for path, expression in zip(files, expressions, strict=True):
                path.write_bytes(expression.encode())
            fmt = run(["dotnet", str(GUARD), *(str(p) for p in files)])
            receipt["syntaxGuard"] = fmt
            if fmt["exit"]:
                raise ValueError("cs-grammar")
    except (ValueError, TypeError, KeyError, OSError) as error:
        receipt.update(reason="format", diagnostic=str(error)[:200], seconds=time.perf_counter()-begin)
        write(target / "adjudication.json", receipt)
        return receipt

    prior = {}
    for stage in (1, 2):
        def build_shard(path):
            frozen = ROOT016 / "source" / path
            contract = frozen / "contract.json"
            initial = frozen / "initial.air.json"
            doc = read(initial)
            scope = read(frozen / "scope.json")
            folder = target / f"stage-{stage}" / path
            folder.mkdir(parents=True)
            if stage == 1:
                before = initial.read_bytes() if arm == "air" else csharp(doc).encode()
                (folder / ("before.air.json" if arm == "air" else "before.cs")).write_bytes(before)
            else:
                preceding, wanted = prior[path]
                before = preceding.read_bytes()
                if sha256(before).hexdigest() != wanted:
                    raise ValueError("CIL-verified intermediate source digest differs")
            if arm == "air":
                candidate, approval = bind(before, contract.read_bytes(), scope, scope, lowered[stage - 1], stage)
                source = folder / "candidate.air.json"
                write(source, candidate)
                write(folder / "air-approval.json", approval)
            else:
                candidate = csharp_edit(before.decode(), doc, scope, expressions[stage - 1], stage, expressions[0])
                source = folder / "candidate.cs"
                source.write_bytes(candidate.encode())
            changed = ["policy", *(scope if stage == 1 else [])]
            stamped = sha(source)
            write(folder / "edit.json", dict(beforeSHA256=sha256(before).hexdigest(), candidateSHA256=stamped,
                  contractSHA256=sha(contract), approved=changed, language=arm))
            result = check(arm, source, contract, oracle(ROOT016, path, row, stage), folder / "candidate.dll")
            write(folder / "verification.json", result)
            return source, stamped, result

        try:
            paths = shards(row)
            records = list(builder.map(build_shard, paths))
            prior = {p: r[:2] for p, r in zip(paths, records, strict=True)}
            proofs = [r[2] for r in records]
            reasons = {p["reason"] for p in proofs}
            runnable = [b for p in proofs for b in p["batches"]]
            reason = next((r for r in ("build", "oracle", "isolation") if r in reasons), None)
            receipt["stages"].append(dict(stage=stage, reason=reason, matched=sum(p["matched"] for p in proofs),
                checks=sum(p["checks"] for p in proofs), compiled=sum("dllSHA256" in p for p in proofs),
                units=sum(len(b["runs"]) for b in runnable), retryUnits=sum(len(b["runs"]) > 1 for b in runnable),
                waitSeconds=sum(b["waiting"] for b in runnable),
                timeoutUnits=sum(r.get("classification") == "timeout" for b in runnable for r in b["runs"])))
        except (ValueError, TypeError, KeyError, OSError) as error:
            receipt["diagnostic"] = str(error)[:200]
            reason = "edit"
        if reason is not None:
            receipt["reason"] = reason
            break
    else:
        receipt["ok"] = True
    receipt["seconds"] = time.perf_counter() - begin
    write(target / "adjudication.json", receipt)
    return receipt
