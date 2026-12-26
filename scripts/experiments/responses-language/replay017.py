"""Verify immutable evidence or replay an existing C# or AIR output offline."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from design017 import ARMS, REPORT, ROOT017, freeze, read, sha
from gate017 import score
from study017 import REFERENCE, register


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "verify", "trial"))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--id")
    parser.add_argument("--arm", choices=ARMS)
    parser.add_argument("--attempt", type=int, choices=(1, 2), default=1)
    args = parser.parse_args()
    if args.action == "freeze":
        if args.output is None:
            parser.error("freeze needs a fresh --output directory")
        freeze(args.output)
        assert register(args.output) == read(REFERENCE)
    elif args.action == "verify":
        digests = read(REPORT / "evidence-sha256.json")
        for file, expected in digests.items():
            if sha(ROOT017 / file) != expected:
                raise ValueError("Evidence SHA-256 differs: " + file)
        print(f"{len(digests)} evidence files match")
    else:
        if not (args.id and args.arm and args.output):
            parser.error("trial needs --id, --arm and a fresh --output directory")
        pair = read(ROOT017 / "live/pairs" / f"{args.id}.json")
        path = ROOT017 / "live" / pair["arms"][args.arm][args.attempt-1]["path"] / "response.txt"
        args.output.mkdir(parents=True)
        with ThreadPoolExecutor(max_workers=2) as executor:
            verdict = score(pair["row"], args.arm, path.read_text(encoding="utf8"), args.output, executor)
        print(verdict)
        raise SystemExit(0 if verdict["ok"] else 1)


if __name__ == "__main__":
    main()
