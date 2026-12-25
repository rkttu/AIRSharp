"""Measure frozen AIR directly from emitted PE/WASM bytes. Does not run model inference."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import importlib.util
from itertools import combinations, product
from pathlib import Path
import subprocess

spec = importlib.util.spec_from_file_location("wasm_study", Path(__file__).with_name("replay-wasm-study.py"))
wasm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wasm)
ROOT, ARTIFACTS, AIR, ENV = wasm.ROOT, wasm.ARTIFACTS, wasm.AIR, wasm.ENV
read, write, sha = wasm.read, wasm.write, wasm.sha
PROBE = ROOT / "scripts/experiments/prompt-binary/bin/Release/net10.0/AirStudyProbe.dll"
IDS = [f"{prefix}{i:02}" for prefix in "PR" for i in range(1, 21)]
FIELDS = ("il", "dll", "instructions", "wasm")


def execute(args, timeout=1200):
    result = subprocess.run([str(arg) for arg in args], cwd=ROOT, env=ENV, capture_output=True,
                            encoding="utf8", errors="replace", timeout=timeout)
    return dict(exit=result.returncode, stdout=result.stdout, stderr=result.stderr)


def require(result):
    if result["exit"]:
        raise RuntimeError(result)
    return result["stdout"]


def actual(path_cil, path_wasm, method, base):
    import json
    pe = json.loads(require(execute(["dotnet", PROBE, "pe", path_cil, method])))
    instruction_hash, instructions = wasm.decode(path_wasm)
    (base / "actual-wasm.txt").write_text(instructions, encoding="utf8", newline="\n")
    write(base / "pe.json", pe)
    return dict(il=pe["methodHash"], dll=sha(path_cil), instructions=instruction_hash, wasm=sha(path_wasm),
                cilPath=str(path_cil.relative_to(ROOT)), wasmPath=str(path_wasm.relative_to(ROOT)))


def metrics(rows, fields=FIELDS):
    cohorts = {"repeat": [r for r in rows if r["id"].startswith("R")],
               "paraphrase": [r for r in rows if r["id"].startswith("P")]}
    partitions = {}
    for group, subset, pairs in [(name, items, list(combinations(items, 2))) for name, items in cohorts.items()] + [
            ("cross", rows, list(product(cohorts["repeat"], cohorts["paraphrase"]))),
            ("overall", rows, list(combinations(rows, 2)))]:
        partitions[group] = {}
        for field in ("raw", "canonical", *fields):
            buckets = {}
            for row in subset:
                if field in row:
                    buckets.setdefault(row[field], []).append(row["id"])
            valid = [r for r in subset if "raw" in r and field in r]
            matches = sum(field in l and field in r and l[field] == r[field] for l, r in pairs)
            available = sum(field in l and field in r for l, r in pairs)
            unique = len(buckets)
            inputs = len({r["raw"] for r in valid})
            partitions[group][field] = dict(unique=unique, matches=matches, plannedPairs=len(pairs),
                observedPairs=available, rate=matches / available if available else None,
                plannedRate=matches / len(pairs) if pairs else None,
                reduction=1 - unique / inputs if inputs else None, groups=list(buckets.values()))
    return partitions


def group_lines(data, output, method):
    by_id = {r["id"]: r for r in data}
    partitions = metrics(data)
    groups = partitions["overall"]["il"]["groups"]
    for ids in groups:
        row = by_id[ids[0]]
        text = require(execute(["ilspycmd", "--disable-updatecheck", "-il", "-t",
                                "AIRSharp.Generated.AirExports", ROOT / row["cilPath"]]))
        if method not in text:
            raise RuntimeError(f"The inspection did not produce {method}.")
        (output / "trials" / ids[0] / "actual.il").write_text(text, encoding="utf8", newline="\n")
    pairs = []
    for l, r in combinations(data, 2):
        pairs.append(dict(ids=[l["id"], r["id"]], **{
            f: l[f] == r[f] if f in l and f in r else None for f in FIELDS}))
    return dict(pairs=pairs, mismatches=[row for row in pairs if len({row[f] for f in FIELDS}) > 1])


def baseline(output):
    cil = {r["id"]: r for r in read(wasm.ORDER / "summary.json")["trials"]}
    web = {r["id"]: r for r in read(ROOT / "docs/evidence/wasm006/summary.json")["order"]["trials"]}
    rows = []
    for trial in IDS:
        base = output / "trials" / trial
        base.mkdir(parents=True)
        source = wasm.ORDER / "trials" / trial / "response.air.json"
        path_cil = ARTIFACTS / f"prompt-binary-005-verified/trials/{trial}/cil/module.dll"
        path_wasm = ARTIFACTS / f"wasm-006-final/order/trials/{trial}/wasm/module.wasm"
        row = dict(id=trial, raw=sha(source), canonical=cil[trial]["canonical"],
                   **actual(path_cil, path_wasm, "OrderTotal", base))
        for key, expected in (("raw",cil[trial]["raw"]), ("raw",web[trial]["raw"]),
             ("canonical",web[trial]["canonical"]), ("il",cil[trial]["il"]), ("dll",cil[trial]["dll"]),
             ("instructions",web[trial]["instructions"]), ("wasm",web[trial]["wasm"])):
            if row[key] != expected:
                raise ValueError(f"{trial}: archived {key} no longer matches.")
        rows.append(row)
    write(output / "summary.json", dict(rows=rows, metrics=metrics(rows), comparison=group_lines(rows, output, "OrderTotal")))


def trial_run(specification, trial, source, base, check):
    contract, cases, name, original_rows = specification
    base.mkdir(parents=True)
    row = dict(id=trial)
    if not source.is_file():
        return dict(row, failure="missing-original")
    row["raw"] = sha(source)
    safe = [source, "--contract", contract, "--approved-sha256", sha(contract), "--json"]
    if check:
        combined = base / "combined"
        args = [AIR, "conformance-wasm", *safe, "--out", combined, "--cases", cases,
                "--approved-cases-sha256", sha(cases)]
        result = execute(args)
        write(base / "conformance-cli.json", result)
        if result["exit"]:
            return dict(row, failure=result["exit"])
        report = read(combined / "conformance.json")
        row["cases"] = len(report["cases"])
        historical = {r["caseId"]: r["actual"] for r in original_rows[trial]}
        row["historicalMatches"] = sum(historical.get(r["caseId"]) == r["expected"] == r["reference"] ==
                                        r["cil"] == r["wasm"] for r in report["cases"])
        path_cil, path_wasm = combined / "cil/module.dll", combined / "module.wasm"
    else:
        path_cil, path_wasm = base / "cil/module.dll", base / "wasm/module.wasm"
        for backend, path in (("cil", path_cil), ("wasm", path_wasm)):
            result = execute([AIR, "build", *safe, "--out", path.parent, "--backend", backend])
            write(base / (backend + "-cli.json"), result)
            if result["exit"]:
                return dict(row, failure=f"{backend}:{result['exit']}")
    receipt = read(path_wasm.parent / "receipt.json")
    row["canonical"] = receipt["ir"]["canonicalSha256"]
    return dict(row, **actual(path_cil, path_wasm, name, base))


def restore_infrastructure_failures(output, rows, specification, sources):
    """Retry each explicit runner-environment rejection once, after the first wave."""
    recovered = []
    for row in rows:
        record = output / "trials" / row["id"] / "conformance-cli.json"
        if row.get("failure") != 5 or not record.is_file():
            recovered.append(row)
            continue
        import json
        errors = json.loads(read(record)["stdout"])["diagnostics"]
        if not any(error["code"] == "AIR5002" and error["path"] == "/executionEnvironment" for error in errors):
            recovered.append(row)
            continue
        retry = output / "retries" / row["id"]
        if (retry / "retry-row.json").is_file():
            second = read(retry / "retry-row.json")
        else:
            candidate = sources / "trials" / row["id"] / "response.air.json"
            second = trial_run(specification, row["id"], candidate, retry, True)
            second["firstFailure"] = dict(diagnostic=errors, path=str(record.relative_to(ROOT)))
            write(retry / "retry-row.json", second)
        recovered.append(second)
    return recovered


def replay(output, cohort, check, control, workers):
    order = cohort == "order"
    sources = wasm.ORDER if order else wasm.FEE
    fixtures = wasm.ORDER_FIX if order else wasm.FEE
    case_file = "cases.json" if order else "isolated-results.json"
    method = "OrderTotal" if order else "FeeTotal"
    contract = fixtures / ("approved.json" if order else "fee-waiver.contract.json")
    cases = fixtures / ("cases.json" if order else "expected-cases.json")
    if not order:
        method = read(contract)["functions"][0]["name"]
    prior = {trial: read(sources / "trials" / trial / case_file) for trial in IDS}
    specification = (contract, cases, method, prior)

    def run(trial):
        row = trial_run(specification, trial, sources / "trials" / trial / "response.air.json",
                        output / "trials" / trial, check)
        print(f"{cohort} {trial}: {row.get('failure', 'built')} {row.get('historicalMatches', '')}", flush=True)
        return row

    with ThreadPoolExecutor(max_workers=workers) as pool:
        rows = list(pool.map(run, IDS))
        controls = list(pool.map(
            lambda n: trial_run(specification, f"C{n:02}", fixtures / "control.air.json",
                                output / "control" / f"C{n:02}", False), range(1, 21))) if control else []
    if check:
        rows = restore_infrastructure_failures(output, rows, specification, sources)
    comparison = group_lines(rows, output, method)
    write(output / "summary.json", dict(revision=require(execute(["git", "rev-parse", "HEAD"])).strip(),
        rows=rows, metrics=metrics(rows), comparison=comparison, controlRows=controls,
        control=metrics(controls)["overall"] if controls else None,
        expectedCases=len(read(cases)) * len(IDS) if check else 0,
        originalLock=wasm.archive_sources()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["baseline", "build", "conformance"])
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cohort", choices=["order", "fee"], default="order")
    parser.add_argument("--control", action="store_true")
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    output = args.output.resolve()
    if not output.is_relative_to(ARTIFACTS) or output == ARTIFACTS or output.exists():
        parser.error("Use a new folder under artifacts.")
    lock = wasm.archive_sources()
    output.mkdir(parents=True)
    write(output / "original-lock.json", lock)
    if args.stage == "baseline":
        baseline(output)
    else:
        replay(output, args.cohort, args.stage == "conformance", args.control, args.workers)
    if wasm.archive_sources() != lock:
        raise RuntimeError("The frozen inputs or original evidence changed.")
