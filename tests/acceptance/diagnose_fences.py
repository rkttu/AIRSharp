"""Post-hoc replay of final responses enclosed in exactly one Markdown fence."""

import argparse
import json
import re
from pathlib import Path

from acceptance import FROZEN, new_run
from corpus import build, json_bytes
from study import assess

fence = chr(96) * 3
ONE_BLOCK = re.compile(
    rf"\A\s*{fence}(?:json|csharp|cs)?[ \t]*\r?\n(?P<code>.*?)\r?\n{fence}[ \t]*\s*\Z",
    re.DOTALL | re.IGNORECASE,
)


def replay(study_path, output):
    trial_results = json.loads(study_path.read_bytes())
    folder = output / "corpus"
    manifest = build(folder)
    if manifest != json.loads(FROZEN.read_bytes()):
        raise RuntimeError("Materialized corpus differs from preregistration.")
    tasks = {trial["id"]: trial for trial in manifest["studies"]}
    rows = []
    for trial in trial_results["trials"]:
        task, arm = trial["id"], trial["arm"]
        final = trial["attempts"][-1]
        raw = final["content"]
        match = ONE_BLOCK.fullmatch(raw)
        if not match or fence in match["code"]:
            continue
        replayed = assess(output, f"{task}-{arm}", arm, match["code"], tasks[task], folder, manifest)
        rows.append(dict(id=task, arm=arm, raw=final["verdict"], afterSingleFenceRemoval=replayed))
    (output / "fence-replay.json").write_bytes(json_bytes(rows))
    print(f"Replayed {len(rows)} final candidates. No new inference or normalized trial results.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--study", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    replay(args.study, new_run(args.output))
