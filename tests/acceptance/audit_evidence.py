"""Cross-check core acceptance evidence and optionally audit archived study results."""

import argparse
import json
import tempfile
from pathlib import Path

from acceptance import FROZEN
from corpus import ROOT, build, digest

EVIDENCE = ROOT / "docs/evidence/core001"


def read(path):
    return json.loads(path.read_bytes())


def require(condition, description):
    if not condition:
        raise RuntimeError(description)


def audit_core():
    artifacts = ROOT / "artifacts"
    artifacts.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=artifacts) as temporary:
        folder = Path(temporary) / "corpus"
        manifest = build(folder)
        require(manifest == read(FROZEN), "Corpus differs from the pinned draft.")
        expected = read(folder / manifest["expanded"]["cases"])

    gates = read(EVIDENCE / "gates.json")
    positive = [result for result in gates if result.get("kind") == "positive-validation"]
    negative = [result for result in gates if result.get("kind") == "negative"]
    require({r["id"] for r in positive} == {r["id"] for r in manifest["positive"]}, "Positive coverage differs.")
    require({r["id"] for r in negative} == {r["id"] for r in manifest["negative"]}, "Negative coverage differs.")
    require(all(r["passed"] for r in gates) and not any(r.get("published") for r in negative), "A candidate gate failed.")
    require(all(set(r["backends"]) == {"csharp", "cil"} and
                all(phase["metadata"] == phase["ilVerify"] == "pass" for phase in r["backends"].values())
                for r in positive), "A backend receipt is missing or failed.")
    faults = read(EVIDENCE / "faults.json")
    require({r["id"] for r in faults} == {"missing_ilverify", "isolated_timeout"} and
            all(r["passed"] and not r["published"] for r in faults), "Failure paths published or were not observed.")
    repeat = read(EVIDENCE / "repro.json")[0]
    require(repeat["passed"] and len(repeat["observations"]) == 3 and
            repeat["observations"][1:] == repeat["observations"][:1] * 2, "Rebuild hashes differ.")

    recorded = read(EVIDENCE / "conformance.json")
    require(recorded["caseCount"] == len(expected) == len(recorded["cases"]), "Differential case count differs.")
    require(recorded["corpusSha256"] == manifest["sha256"][manifest["expanded"]["cases"]], "Unexpected corpus SHA.")
    for case, result in zip(expected, recorded["cases"], strict=True):
        require(result["caseId"] == case["caseId"] and result["function"] == case["function"] and
                all(json.dumps(result[arm], sort_keys=True) == json.dumps(case["expected"], sort_keys=True)
                    for arm in ("expected", "csharp", "cil", "reference")),
                f"Independent result differs for {case['caseId']}.")

    return manifest, dict(positive=len(positive), negative=len(negative), differential=len(expected))


def audit_historical_study(manifest):
    from study import PROTOCOL, summary

    study = read(EVIDENCE / "study-results.json")
    require(study["protocolSha256"] == digest(PROTOCOL.read_bytes()) and
            study["corpusSha256"] == digest(FROZEN.read_bytes()), "Study inputs differ from preregistration.")
    keys = {(row["id"], row["arm"]) for row in study["trials"]}
    protocol = read(PROTOCOL)
    require(len(study["trials"]) == len(keys) and
            keys == {(item["id"], arm) for item in manifest["studies"] for arm in protocol["arms"]},
            "Incomplete or duplicate paired trials.")
    require(all(1 <= len(row["attempts"]) <= 1 + protocol["max_revisions"] for row in study["trials"]),
            "Trial attempt budget differs from the protocol.")
    for row in study["trials"]:
        for attempt in row["attempts"]:
            require(digest(attempt["content"].encode()) == attempt["verdict"]["candidateSha256"],
                    f"Raw response hash differs for {row['id']} {row['arm']}.")
    require(summary(study["trials"], study["probes"]) == study["summary"], "Study metrics do not recalculate.")
    return dict(pairedTasks=len(keys)//2, summary=study["summary"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--include-historical-study", action="store_true",
                        help="Also check saved study data. This does not run model inference.")
    args = parser.parse_args()
    manifest, result = audit_core()
    if args.include_historical_study:
        result["historicalStudy"] = audit_historical_study(manifest)
    print(json.dumps(result, ensure_ascii=True))


if __name__ == "__main__":
    main()
