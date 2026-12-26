"""Recreate frozen inputs or replay a saved trial offline without changing its verdict."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent / "cross-domain"))

from design016 import freeze, read, sha, verify_lock, write
from gate016 import adjudicate, oracle, shards
from runtime import isolated
from study016 import ARTIFACT, REFERENCE


def validation_failures(root, ledger, output):
    """Replay failed guest batches against exact old DLL and input hashes, one at a time."""
    target = output / "posthoc-isolation.json"
    if target.exists():
        raise ValueError("Use a new replay directory")
    frozen = root / "frozen"
    entries = []
    for pair in ledger["pairs"]:
        for arm, attempts in pair["arms"].items():
            for attempt in attempts:
                target_root = root / "live" / attempt["path"]
                row = pair["row"]
                for stage in attempt["validation"]["stages"]:
                    if stage["reason"] != "isolation":
                        continue
                    for path in shards(row):
                        folder = target_root / f"stage-{stage['stage']}" / path
                        proof = read(folder / "verification.json")
                        module = folder / "candidate.dll"
                        if not module.exists():
                            continue
                        stamp = sha(module)
                        if stamp != proof["dllSha256"]:
                            raise ValueError("The old failed DLL changed")
                        cases = oracle(frozen, path, row, stage["stage"])
                        cursor = 0
                        for batch in proof["executions"]:
                            block = cases[cursor:cursor + batch["count"]]
                            if batch["call"]["exit"]:
                                result = isolated(module, block)
                                entries.append(dict(id=row["id"], arm=arm, attempt=attempt["path"],
                                    shard=path.as_posix(), stage=stage["stage"], start=cursor, sha256=stamp,
                                    originalExit=batch["call"]["exit"], postHoc=result))
                            cursor += batch["count"]
    write(target, entries)
    return entries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "trial", "isolation"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--root", type=Path, default=ARTIFACT)
    parser.add_argument("--id")
    parser.add_argument("--arm", choices=("api", "codex"))
    parser.add_argument("--attempt", type=int, choices=(1, 2), default=1)
    args = parser.parse_args()
    expected = read(REFERENCE)["frozenSHA256"]
    if args.action == "freeze":
        freeze(args.output)
        verify_lock(args.output, expected)
        return
    verify_lock(args.root / "frozen", expected)
    ledger = read(args.root / "live/ledger.json")
    if args.action == "isolation":
        entries = validation_failures(args.root, ledger, args.output)
        print(f"Serial post-hoc guest replay: {sum(p['postHoc']['ok'] for p in entries)}/{len(entries)}")
        return
    if not args.id or not args.arm:
        parser.error("trial requires --id and --arm")
    row = next(p for p in ledger["pairs"] if p["row"]["id"] == args.id)
    attempt = row["arms"][args.arm][args.attempt - 1]
    reply = args.root / "live" / attempt["path"] / "response.txt"
    args.output.mkdir(parents=True)
    with ThreadPoolExecutor(max_workers=1) as builder:
        print(adjudicate(args.root / "frozen", row["row"], reply.read_text(encoding="utf8"), args.output, builder))


if __name__ == "__main__":
    main()
