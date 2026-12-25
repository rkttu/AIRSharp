"""Score the frozen first responses through AIRSharp and the existing isolated CIL runner."""
import argparse
import base64
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import difflib
import itertools
import json
import os
from pathlib import Path
import subprocess
import time

from protocol import CORE, FEATURE, ROOT, check_locked, read, sha, write

F = FEATURE / "fixtures"
AIR = CORE / "air.exe"
PROBE = Path(__file__).parent / "bin/Release/net10.0/AirStudyProbe.dll"
RUNNER = ROOT / "src/AIRSharp.SandboxRunner/bin/Release/net10.0"
SCRIPT = ROOT / "scripts/run-isolated.sh"
ENV = dict(os.environ, DOTNET_CLI_HOME=str(ROOT / ".tooling/dotnet"),
           NUGET_PACKAGES=str(ROOT / ".tooling/nuget/packages"), DOTNET_CLI_UI_LANGUAGE="en-US",
           AIRSHARP_ISOLATION="wsl-ubuntu")


def command(args, timeout=90):
    try:
        p = subprocess.run([str(arg) for arg in args], cwd=ROOT, env=ENV, text=True, encoding="utf8",
                           errors="replace", capture_output=True, timeout=timeout)
        return dict(exit=p.returncode, stdout=p.stdout, stderr=p.stderr)
    except subprocess.TimeoutExpired as error:
        return dict(exit=124, stdout=(error.stdout or b"").decode("utf8", "replace"),
                    stderr=(error.stderr or b"").decode("utf8", "replace"), timedOut=True)


def value(result):
    try:
        return json.loads(result["stdout"]) if result["exit"] == 0 else None
    except ValueError:
        return None


def cli(action, candidate, *args):
    return command([AIR, action, candidate, "--contract", F / "approved.json",
                    "--approved-sha256", sha(F / "approved.json"), *args, "--json"])


def wsl_path(path):
    path = path.resolve()
    return "/mnt/" + path.drive[0].lower() + "/" + path.as_posix()[3:]


def run_case(dll, arguments):
    payload = base64.b64encode(json.dumps(arguments, separators=(",", ":")).encode()).decode()
    result = command(["wsl", "-d", "Ubuntu", "--exec", "/bin/bash", wsl_path(SCRIPT),
                      wsl_path(RUNNER), wsl_path(dll), "OrderTotal", payload], 25)
    actual = value(result)
    if not isinstance(actual, dict) or sorted(actual) not in (["value"], ["failure"]):
        return None, result
    return actual, None


def score(directory, trial, candidate, run=True):
    directory.mkdir(parents=True, exist_ok=True)
    row = dict(id=trial["id"], group=trial["group"], validated=False, built=False, correct=False,
               correctCases=0, observedCases=0, differentialMatches=0, differentialCases=0)
    file = directory / "score.json"
    if not candidate.is_file():
        row["failure"] = "no-response"
        write(file, row)
        return row

    row["raw"] = sha(candidate)
    validate = cli("validate", candidate)
    write(directory / "validate.json", validate)
    verified = value(validate)
    if verified is None:
        row["failure"] = "validate"
        write(file, row)
        return row
    row["validated"] = True
    row["canonical"] = verified["ir"]["canonicalSha256"]
    canon = directory / "canonical.air.json"
    find = command(["dotnet", PROBE, "interpret", candidate, F / "approved.json", F / "cases.json", canon])
    write(directory / "interpreter.json", find)
    reference = value(find)
    if reference is None or sha(canon) != row["canonical"]:
        raise RuntimeError(f"Canonical probe failed: {trial['id']}")
    row["idempotent"] = reference["idempotent"]

    build = cli("build", candidate, "--backend", "cil", "--out", directory / "cil")
    write(directory / "build.json", build)
    if build["exit"] != 0:
        row["failure"] = "build"
        write(file, row)
        return row
    row["built"] = True
    dll = directory / "cil/module.dll"
    row["dll"] = sha(dll)
    pe = command(["dotnet", PROBE, "pe", dll])
    metadata = value(pe)
    if metadata is None:
        raise RuntimeError(f"Could not inspect method IL: {trial['id']}")
    write(directory / "pe.json", metadata)
    row.update(il=metadata["methodHash"], mvid=metadata["mvid"])

    if run:
        cases = read(F / "cases.json")
        observations = []
        for case, interpretation in zip(cases, reference["results"], strict=True):
            actual, error = run_case(dll, case["arguments"])
            observations.append(dict(**case, actual=actual, reference=interpretation, error=error))
        row["observedCases"] = sum(r["actual"] is not None for r in observations)
        row["correctCases"] = sum(r["expected"] == r["actual"] for r in observations)
        row["correct"] = row["correctCases"] == len(cases)
        row["differentialCases"] = sum(r["actual"] is not None and "harnessFailure" not in r["reference"] for r in observations)
        row["differentialMatches"] = sum(r["actual"] == r["reference"] for r in observations)
        if row["observedCases"] == len(cases):
            row["behavior"] = json.dumps([case["actual"] for case in observations], sort_keys=True, separators=(",", ":"))
        elif row["observedCases"] < len(cases):
            row["failure"] = "isolation"
        write(directory / "cases.json", observations)
    write(file, row)
    return row


def collect(output, workers):
    protocol = read(output / "protocol.json")
    check_locked(protocol)
    scheduled = protocol["trials"].copy()
    start = time.monotonic()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        pending = {}
        for i in range(1, 21):
            trial = dict(id=f"C{i:02}", group="control")
            pending[pool.submit(score, output / "control" / trial["id"], trial, F / "control.air.json", i == 1)] = trial
        for label in ("space-order", "branch-reversal", "wrong-shipping"):
            trial = dict(id=label, group="metamorphic")
            pending[pool.submit(score, output / "metamorphic" / label, trial, F / (label + ".air.json"))] = trial
        while scheduled or pending:
            for item in scheduled[:]:
                directory = output / "trials" / item["id"]
                if (directory / "inference.json").exists() or time.monotonic() - start >= 800:
                    pending[pool.submit(score, directory, item, directory / "response.air.json")] = item
                    scheduled.remove(item)
            for job in tuple(pending):
                if job.done():
                    row = job.result()
                    print(f"{row['id']}: valid={row['validated']} built={row['built']} "
                          f"correct={row['correctCases']}/{row['observedCases']}", flush=True)
                    del pending[job]
            if scheduled or pending:
                time.sleep(.4)
    check_locked(protocol)


METRICS = ("raw", "canonical", "il", "dll", "behavior", "mvid")


def pairs(first, second=None):
    left = Counter(first)
    if second is None:
        n = sum(left.values())
        total = n * (n-1) // 2
        matches = sum(k * (k-1) // 2 for k in left.values())
        return dict(n=n, unique=len(left), matches=matches, total=total, rate=matches/total if total else None)
    right = Counter(second)
    total = sum(left.values()) * sum(right.values())
    matches = sum(n * right[key] for key, n in left.items())
    return dict(nLeft=sum(left.values()), nRight=sum(right.values()), unique=len(left.keys() | right.keys()),
                shared=len(left.keys() & right.keys()), matches=matches, total=total, rate=matches/total if total else None)


def reductions(rows):
    ans = {}
    for source, dest in (("raw","canonical"), ("canonical","il"), ("il","dll"), ("raw","dll")):
        eligible = [r for r in rows if source in r and dest in r]
        a = len({r[source] for r in eligible})
        b = len({r[dest] for r in eligible})
        ans[f"{source}-{dest}"] = dict(n=len(eligible), inputUnique=a, outputUnique=b, rate=1-b/a if a else None)
    return ans


def summarize(rows):
    n = len(rows)
    return dict(planned=n, validated=sum(r["validated"] for r in rows), built=sum(r["built"] for r in rows),
        idempotent=sum(r.get("idempotent", False) for r in rows),
        correct=sum(r["correct"] for r in rows), correctCases=sum(r["correctCases"] for r in rows),
        plannedCases=80*n, observedCases=sum(r["observedCases"] for r in rows),
        diffCases=sum(r["differentialCases"] for r in rows), diffMatches=sum(r["differentialMatches"] for r in rows),
        stages={metric:pairs([r[metric] for r in rows if metric in r]) for metric in METRICS},
        failures=Counter(r["failure"] for r in rows if "failure" in r), reductions=reductions(rows))


def compare(output, rows):
    possible = [(a,b) for a,b in itertools.combinations(rows, 2) if a.get("il") and b.get("il") and a["il"] != b["il"]]
    if not possible:
        return None
    left, right = min(possible, key=lambda pair: (not (pair[0]["correct"] and pair[1]["correct"]),
                                                   pair[0]["group"] != pair[1]["group"]))
    representatives = []
    for row in (left, right):
        folder = output / "trials" / row["id"]
        disassembly = command(["ilspycmd", "--disable-updatecheck", "-il", "-t", "AIRSharp.Generated.AirExports",
                               folder / "cil/module.dll"])
        (folder / "actual.il").write_text(disassembly["stdout"], encoding="utf8")
        representatives.append(disassembly)
    a, b = [read(output / "trials" / row["id"] / "cases.json") for row in (left, right)]
    return dict(trials=[left["id"], right["id"]], bothCorrect=left["correct"] and right["correct"],
        divergentCases=[dict(case=x["caseId"], arguments=x["arguments"], expected=x["expected"],
                             left=x["actual"], right=y["actual"]) for x,y in zip(a,b) if x["actual"] != y["actual"]],
        ilDiff=list(difflib.unified_diff(representatives[0]["stdout"].splitlines(), representatives[1]["stdout"].splitlines())))


def summarize_output(output):
    protocol = read(output / "protocol.json")
    rows = [read(output / "trials" / p["id"] / "score.json") for p in sorted(protocol["trials"], key=lambda p:p["id"])]
    a = [r for r in rows if r["group"]=="repeat"]
    b = [r for r in rows if r["group"]=="paraphrase"]
    control = [read(output / "control" / f"C{i:02}" / "score.json") for i in range(1,21)]
    metamorphic = [read(p) for p in sorted((output / "metamorphic").glob("*/score.json"))]
    write(output / "summary.json", dict(repeat=summarize(a), paraphrase=summarize(b), total=summarize(rows),
        cross={m:pairs([r[m] for r in a if m in r], [r[m] for r in b if m in r]) for m in METRICS},
        crossReductions=reductions(rows), control=summarize(control), metamorphic=metamorphic,
        representative=compare(output, rows), trials=rows))


if __name__ == "__main__":
    cli_parser = argparse.ArgumentParser()
    cli_parser.add_argument("phase", choices=["collect", "summarize"])
    cli_parser.add_argument("output", type=Path)
    cli_parser.add_argument("--workers", type=int, default=8)
    args = cli_parser.parse_args()
    if args.phase == "collect":
        collect(args.output.resolve(), args.workers)
    else:
        summarize_output(args.output.resolve())
