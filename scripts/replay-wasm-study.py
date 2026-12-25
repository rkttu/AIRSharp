"""Replay the fixed order and fee cohorts through the Wasmtime CLI path, without inference."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import difflib
import hashlib
import json
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "artifacts"
AIR = ROOT / "src/AIRSharp.Cli/bin/Release/net10.0/air.exe"
ORDER = ROOT / "docs/evidence/prompt-binary005"
ORDER_FIX = ROOT / "specs/005-prompt-binary-reproducibility/fixtures"
FEE = ARTIFACTS / "cil-repro-004-verified"
OLD_FEE = ARTIFACTS / "prompt-study-20261225"
ENV = dict(os.environ, AIRSHARP_ISOLATION="wsl-ubuntu", DOTNET_CLI_HOME=str(ROOT / ".tooling/dotnet"),
           NUGET_PACKAGES=str(ROOT / ".tooling/nuget/packages"))

OPERATORS = {0x00:"unreachable",0x04:"if",0x05:"else",0x0b:"end",0x10:"call",0x20:"local.get",0x21:"local.set",
             0x41:"i32.const",0x42:"i64.const",0x46:"i32.eq",0x48:"i32.lt_s",0x4a:"i32.gt_s",0x4c:"i32.le_s",
             0x53:"i64.lt_s",0x55:"i64.gt_s",0x72:"i32.or",0x7c:"i64.add",0x7d:"i64.sub",0x7e:"i64.mul",
             0xa7:"i32.wrap_i64",0xac:"i64.extend_i32_s"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sha(path):
    return digest(path.read_bytes())


def leb(data, index, signed=False):
    value, shift = 0, 0
    while index < len(data):
        item = data[index]
        index += 1
        value |= (item & 127) << shift
        shift += 7
        if item < 128:
            if signed and item & 64:
                value -= 1 << shift
            return value, index
    raise ValueError("Truncated LEB128.")


def decode(path):
    data = path.read_bytes()
    blobs, lines = [], []
    offset = 8
    while offset < len(data):
        section = data[offset]
        size, start = leb(data, offset + 1)
        offset = start + size
        if section != 10:
            continue
        amount, index = leb(data, start)
        for i in range(amount):
            nbytes, begin = leb(data, index)
            index = begin + nbytes
            group_count, current = leb(data, begin)
            for _ in range(group_count):
                _, next_group = leb(data, current)
                current = next_group + 1
            body_start = current
            blobs.append(data[current:index])
            lines.append(f"function {i}")
            while current < index:
                op_offset = current - body_start
                op = data[current]
                current += 1
                operand = ""
                if op in (0x10, 0x20, 0x21, 0x41, 0x42):
                    number, current = leb(data, current, signed=op in (0x41,0x42))
                    operand = f" {number}"
                elif op == 0x04:
                    operand = " i32" if data[current] == 0x7f else " void"
                    current += 1
                lines.append(f"{op_offset:04x}: {OPERATORS[op]}{operand}")
    if len(blobs) != 1:
        raise ValueError("The two study corpora require exactly one public function.")
    return digest(blobs[0]), "\n".join(lines) + "\n"


def invoke(args):
    try:
        result = subprocess.run([str(p) for p in args], cwd=ROOT, env=ENV, capture_output=True,
                                encoding="utf8", errors="replace", timeout=45)
        return dict(exit=result.returncode, stdout=result.stdout, stderr=result.stderr)
    except subprocess.TimeoutExpired:
        return dict(exit=124, stdout="", stderr="host timeout")


def task(base, trial, candidate, contract, corpus, old_results=None):
    base.mkdir(parents=True, exist_ok=True)
    row = dict(id=trial["id"], group=trial["group"], built=False, matched=0, observed=0, missingCilCases=0)
    if not candidate.is_file():
        row["failure"] = "no-original-response"
        write(base / "result.json", row)
        return row
    row["raw"] = sha(candidate)
    expected_raw = trial.get("raw")
    if expected_raw and expected_raw != row["raw"]:
        raise RuntimeError(f"Original response changed: {trial['id']}")
    out = base / "wasm"
    options = [candidate, "--contract", contract, "--approved-sha256", sha(contract), "--out", out, "--json"]
    test = corpus is not None
    args = ([AIR, "conformance-wasm", *options, "--cases", corpus, "--approved-cases-sha256", sha(corpus),
             "--compare-with", "reference"] if test else [AIR, "build", *options, "--backend", "wasm"])
    feedback = invoke(args)
    write(base / "cli.json", feedback)
    if feedback["exit"] != 0:
        row["failure"] = f"cli-{feedback['exit']}"
        write(base / "result.json", row)
        return row
    module = out / "module.wasm"
    row["built"] = True
    row["wasm"] = sha(module)
    receipt = read(out / "receipt.json")
    if row["wasm"] != receipt["artifacts"][0]["sha256"] or row["raw"] != receipt["ir"]["rawSha256"]:
        raise RuntimeError("Build receipt disagrees with the bytes.")
    row["canonical"] = receipt["ir"]["canonicalSha256"]
    row["instructions"], text = decode(module)
    (base / "actual-wasm.txt").write_text(text, encoding="utf8", newline="\n")
    if test:
        cases = read(out / "conformance.json")["cases"]
        previous = {case["caseId"]: case for case in old_results}
        row["observed"] = len(cases)
        row["matched"] = sum(x["wasm"] == x["expected"] == x["reference"] ==
                             previous.get(x["caseId"], {}).get("actual")
                             for x in cases)
        row["missingCilCases"] = sum(previous.get(x["caseId"], {}).get("actual") is None for x in cases)
        row["correct"] = len(cases) == len(read(corpus)) and all(x["wasm"] == x["expected"] for x in cases)
        row["behavior"] = json.dumps([x["wasm"] for x in cases], sort_keys=True, separators=(",", ":"))
    write(base / "result.json", row)
    return row


FIELDS = ("raw", "canonical", "instructions", "wasm", "behavior")


def pairs(a, b=None):
    l = Counter(a)
    if b is None:
        n = sum(l.values())
        denominator = n*(n-1)//2
        numerator = sum(x*(x-1)//2 for x in l.values())
        return dict(n=n, unique=len(l), matches=numerator, total=denominator,
                    rate=numerator/denominator if denominator else None)
    r = Counter(b)
    denominator = sum(l.values()) * sum(r.values())
    numerator = sum(n*r[value] for value,n in l.items())
    return dict(unique=len(l.keys() | r.keys()), shared=len(l.keys() & r.keys()), matches=numerator,
                total=denominator, rate=numerator/denominator if denominator else None)


def reduction(rows, a, b):
    same = [row for row in rows if a in row and b in row]
    u = len({row[a] for row in same})
    v = len({row[b] for row in same})
    return dict(n=len(same), inputUnique=u, outputUnique=v, rate=1-v/u if u else None)


def summary(rows):
    return dict(total=len(rows), built=sum(row["built"] for row in rows), correct=sum(row.get("correct", False) for row in rows),
                observed=sum(row["observed"] for row in rows), matched=sum(row["matched"] for row in rows),
                missingCilCases=sum(row["missingCilCases"] for row in rows),
                metrics={key:pairs([row[key] for row in rows if key in row]) for key in FIELDS},
                reductions={f"{a}-{b}":reduction(rows,a,b) for a,b in
                            (("raw","instructions"),("canonical","instructions"),("instructions","wasm"),("raw","wasm"))},
                failures=Counter(row["failure"] for row in rows if "failure" in row))


def archive_sources():
    paths = [ORDER / "summary.json", FEE / "summary.json", OLD_FEE / "summary.json",
             ORDER_FIX / "approved.json", ORDER_FIX / "cases.json", ORDER_FIX / "control.air.json",
             FEE / "fee-waiver.contract.json", FEE / "expected-cases.json", FEE / "control.air.json"]
    for prefix in ("R", "P"):
        for i in range(1,21):
            item = f"{prefix}{i:02}"
            paths += [ORDER / "trials" / item / "response.air.json", ORDER / "trials" / item / "cases.json",
                      FEE / "trials" / item / "response.air.json", FEE / "trials" / item / "isolated-results.json"]
    return {path.relative_to(ROOT).as_posix(): sha(path) for path in paths if path.is_file()}


def replay(output, workers):
    if output == ARTIFACTS or not output.is_relative_to(ARTIFACTS):
        raise ValueError("Choose a new experiment directory under artifacts.")
    output.mkdir(parents=True)
    initial = archive_sources()
    write(output / "original-lock.json", initial)
    order_before = {row["id"]:row for row in read(ORDER / "summary.json")["trials"]}
    old_fee = {row["id"]:row for row in read(OLD_FEE / "summary.json")["trialRecords"] if row["group"] != "control"}
    final = {}
    for cohort, old in (("order", order_before), ("fee", old_fee)):
        folder = output / cohort
        order = cohort == "order"
        fixtures = ORDER_FIX if order else FEE
        contract = fixtures / ("approved.json" if order else "fee-waiver.contract.json")
        cases = fixtures / ("cases.json" if order else "expected-cases.json")
        inputs = ORDER if order else FEE

        rows = []
        controls = []
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {}
            for prefix, group in (("R","repeat"),("P","paraphrase")):
                for i in range(1,21):
                    name=f"{prefix}{i:02}"
                    source = inputs / "trials" / name
                    case_file = source / ("cases.json" if order else "isolated-results.json")
                    previous = read(case_file) if case_file.exists() else []
                    raw = old.get(name,{}).get("raw" if order else "airRawSha256")
                    trial = dict(id=name, group=group, raw=raw)
                    futures[pool.submit(task, folder / "trials" / name, trial, source / "response.air.json",
                                        contract, cases, previous)] = False
            for i in range(1,21):
                name=f"C{i:02}"
                trial=dict(id=name, group="control")
                futures[pool.submit(task, folder / "control" / name, trial, fixtures / "control.air.json",
                                    contract, None)] = True
            for done in as_completed(futures):
                row = done.result()
                (controls if futures[done] else rows).append(row)
                print(f"{cohort} {row['id']} built={row['built']} matched={row['matched']}/{row['observed']}", flush=True)
        rows.sort(key=lambda row:row["id"])
        a=[r for r in rows if r["group"]=="repeat"]
        b=[r for r in rows if r["group"]=="paraphrase"]
        built = [r for r in rows if r["built"]]
        sample = next(((l,r) for i,l in enumerate(built) for r in built[i+1:]
                       if l["instructions"] != r["instructions"]), None)
        representative = None
        if sample:
            l,r = [row["id"] for row in sample]
            decoded = [(folder / "trials" / name / "actual-wasm.txt").read_text(encoding="utf8").splitlines()
                       for name in (l,r)]
            representative = dict(trials=[l,r], diff=list(difflib.unified_diff(*decoded, fromfile=l, tofile=r, lineterm="")))
        overall = summary(rows)
        final[cohort] = dict(repeat=summary(a), paraphrase=summary(b), overall=overall,
            cross={key:pairs([r[key] for r in a if key in r],[r[key] for r in b if key in r]) for key in FIELDS},
            crossReductions=overall["reductions"],
            control=summary(controls), representative=representative, trials=rows)
    if initial != archive_sources():
        raise RuntimeError("Frozen original evidence changed.")
    write(output / "summary.json", final)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    replay(args.output.resolve(), args.workers)
