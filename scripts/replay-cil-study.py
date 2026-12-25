"""Replay original AIR bytes without invoking Codex or changing frozen evidence."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "artifacts"
LOCK = ROOT / "specs/004-cil-reproducibility/corpus-lock.json"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def inventory(source):
    return [{"path": path.relative_to(source).as_posix(), "sha256": sha(path), "bytes": path.stat().st_size}
            for path in sorted(source.rglob("*"), key=lambda p: p.as_posix().casefold()) if path.is_file()]


def load_verifier(previous, output):
    # Reuse the locked prior harness for the same build, ILSpy and WSL execution conditions.
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(previous))
    spec = importlib.util.spec_from_file_location("frozen_verifier", previous / "verify.py")
    verifier = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(verifier)
    verifier.HERE = output
    verifier.CONTRACT = output / "fee-waiver.contract.json"
    verifier.prepare()
    return verifier


def pairs(values):
    counts = Counter(values)
    n = len(values)
    return dict(sample=n, unique=len(counts), equalPairs=sum(k * (k - 1) // 2 for k in counts.values()),
                totalPairs=n * (n - 1) // 2)


def cross(left, right):
    a, b = Counter(left), Counter(right)
    return dict(uniqueTogether=len(a.keys() | b.keys()), equalPairs=sum(count * b[key] for key, count in a.items()),
                totalPairs=sum(a.values()) * sum(b.values()))


FIELDS = {"il": "methodILSha256", "mvid": "mvid", "dll": "dllSha256"}


def summarize(old, new, validated):
    def categorized(rows):
        groups = {name: [] for name in ("repeat", "paraphrase", "control")}
        for row in rows.values():
            group = {"R": "repeat", "P": "paraphrase", "C": "control"}[row["id"][0]]
            groups[group].append(row)
        groups["all"] = groups["repeat"] + groups["paraphrase"]
        result = {name: {metric: pairs([row[key] for row in group]) for metric, key in FIELDS.items()}
                  for name, group in groups.items()}
        result["betweenArms"] = {metric: cross([r[key] for r in groups["repeat"]], [r[key] for r in groups["paraphrase"]])
                                 for metric, key in FIELDS.items()}
        return result

    return dict(old=categorized(old), new=categorized(new), verifiedCopies=len(validated),
        replayCases=sum(row.get("boundaryCases", 0) for row in validated if row["group"] != "control"),
        replayCasesPassed=sum(row.get("boundaryCasesPassed", 0) for row in validated if row["group"] != "control"),
        representative={trial: {"old": old[trial], "new": new[trial]} for trial in ("R01", "R15")})


def replay(previous, output, workers):
    if not previous.is_relative_to(ARTIFACTS) or not output.is_relative_to(ARTIFACTS) or output == ARTIFACTS:
        raise ValueError("Choose source and output directories under artifacts.")
    if output.is_relative_to(previous) or previous.is_relative_to(output):
        raise ValueError("The replay must use a separate output directory.")
    output.mkdir(parents=True, exist_ok=True)
    if {item.name for item in output.iterdir()} - {"prior-files-before.json"}:
        raise ValueError("Choose a fresh output directory.")
    before = inventory(previous)
    if (output / "prior-files-before.json").exists() and before != read(output / "prior-files-before.json"):
        raise ValueError("Previous evidence changed after the initial inventory.")
    write(output / "prior-files-before.json", before)

    lock = read(LOCK)
    for relative, expected in lock["files"].items():
        if sha(previous / relative) != expected:
            raise ValueError(f"Frozen source mismatch: {relative}")

    verifier = load_verifier(previous, output)
    for name in ("fee-waiver.contract.json", "control.air.json", "expected-cases.json"):
        if sha(output / name) != lock["files"][name]:
            raise ValueError(f"Replay setup changed the fixed input: {name}")

    protocol = read(previous / "protocol.json")
    before_summary = read(previous / "summary.json")
    before_by_id = {row["id"]: row for row in before_summary["trialRecords"]}
    for trial in protocol["trials"]:
        name = trial["id"]
        old = previous / "trials" / name
        new = output / "trials" / name
        new.mkdir(parents=True)
        for filename in ("response.air.json", "inference.json"):
            shutil.copyfile(old / filename, new / filename)
        if sha(new / "response.air.json") != before_by_id[name]["airRawSha256"]:
            raise ValueError(f"Original response copy mismatch: {name}")

    cases = read(output / "expected-cases.json")
    controls = [dict(id=f"C{i:02}", group="control") for i in range(1, 21)]
    records = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(verifier.verify, t, cases, t["group"] == "control") for t in protocol["trials"] + controls]
        for finished in as_completed(futures):
            row = finished.result()
            print(f"{row['id']}: build={row['built']} isolated={row.get('boundaryCasesPassed', 'build control')}", flush=True)
            records.append(row)
    for row in records:
        old = before_by_id[row["id"]]
        if not row["built"] or not row.get("cilInstructionsSha256"):
            raise RuntimeError(f"Replay build or disassembly failed: {row['id']}")
        if (row["airRawSha256"], row["airCanonicalSha256"]) != (old["airRawSha256"], old["airCanonicalSha256"]):
            raise RuntimeError(f"AIR hash changed: {row['id']}")
        if "boundaryCases" in row and not row["executionPassed"]:
            raise RuntimeError(f"Replay boundary check failed: {row['id']}")

    shutil.copyfile(previous / "read-pe-methods.ps1", output / "read-pe-methods.ps1")
    subprocess.run(["pwsh", "-NoProfile", "-File", str(output / "read-pe-methods.ps1")], cwd=ROOT, check=True)
    old = {row["id"]: row for row in read(previous / "pe-methods.json")}
    new = {row["id"]: row for row in read(output / "pe-methods.json")}
    if len(old) != 60 or len(new) != 60 or old.keys() != new.keys():
        raise ValueError("Incomplete PE evidence.")
    for row in records:
        if new[row["id"]]["dllSha256"] != row["dllSha256"]:
            raise ValueError(f"Build receipt differs from the emitted DLL: {row['id']}")

    after = inventory(previous)
    write(output / "prior-files-after.json", after)
    if before != after:
        raise ValueError("Previous experiment evidence was modified.")
    summary = summarize(old, new, records)
    summary.update(source=str(previous), sourceFilesPreserved=len(before), noInference=True)
    write(output / "summary.json", summary)
    print(json.dumps(summary["new"], ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", type=Path, default=ARTIFACTS / "prompt-study-20261225")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=3)
    options = parser.parse_args()
    replay(options.previous.resolve(), options.output.resolve(), options.workers)
