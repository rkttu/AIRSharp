"""Materialize the frozen draft corpus and exercise Feature 001 end to end."""

import argparse
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

from corpus import ROOT, build, digest, json_bytes

FROZEN = Path(__file__).with_name("corpus-lock.json")
CLI_REL = Path("src/AIRSharp.Cli/bin/Release/net10.0")
RUNNER_REL = Path("src/AIRSharp.SandboxRunner/bin/Release/net10.0")
ENV = dict(os.environ, AIRSHARP_ISOLATION="wsl-ubuntu" if os.name == "nt" else "linux-systemd")


def new_run(path):
    output = path.resolve()
    if not output.is_relative_to(ROOT / "artifacts") or output == ROOT / "artifacts":
        raise ValueError("Choose a new run directory within artifacts.")
    output.mkdir(parents=True)
    return output


def invoke(project, *arguments, timeout=1300):
    executable = project / CLI_REL / ("air.exe" if os.name == "nt" else "air")
    started = time.monotonic()
    result = subprocess.run([executable, *map(str, arguments), "--json"], cwd=project, env=ENV,
                            encoding="utf-8", capture_output=True, timeout=timeout)
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise RuntimeError(f"CLI emitted no valid JSON: {result.returncode} {result.stderr}") from error
    return result.returncode, payload, round(time.monotonic() - started, 3)


def summarize(run, item, expected_exit, expected_code=None):
    exit_code, body, seconds = run
    diagnostics = body.get("diagnostics", [])
    observed_code = diagnostics[0]["code"] if diagnostics else None
    row = dict(id=item, exitCode=exit_code, expectedExitCode=expected_exit, code=observed_code,
               expectedCode=expected_code, seconds=seconds, passed=exit_code == expected_exit and observed_code == expected_code)
    if diagnostics:
        row["diagnostic"] = diagnostics[0]
    return row


def input_args(folder, manifest, case):
    return [folder / case["candidate"], "--contract", folder / case["contract"],
            "--approved-sha256", manifest["sha256"][case["contract"]]]


def verify_receipt(directory):
    receipt = json.loads((directory / "receipt.json").read_bytes())
    for field in ("validation", "generation", "metadata", "ilVerify"):
        if receipt["phases"][field] != "pass":
            raise RuntimeError(f"Build did not pass {field}.")
    for artifact in receipt["artifacts"]:
        if digest((directory / artifact["path"]).read_bytes()) != artifact["sha256"]:
            raise RuntimeError(f"Build artifact hash mismatch: {artifact['path']}")
    return receipt


def gates(folder, manifest, output):
    rows = []
    for item in manifest["positive"]:
        args = input_args(folder, manifest, item)
        validation = summarize(invoke(ROOT, "validate", *args), item["id"], 0)
        receipts = {}
        for backend in ("csharp", "cil"):
            artifact = output / "positive" / item["id"] / backend
            observed = invoke(ROOT, "build", *args, "--backend", backend, "--out", artifact)
            row = summarize(observed, f"{item['id']}_{backend}", 0)
            if row["passed"]:
                receipt = verify_receipt(artifact)
                row["artifacts"] = receipt["artifacts"]
                receipts[backend] = verify_receipt(artifact)["phases"]
            rows.append(row)
        rows.append(dict(validation, kind="positive-validation", backends=receipts))

    for item in manifest["negative"]:
        args = input_args(folder, manifest, item)
        validation = summarize(invoke(ROOT, "validate", *args), item["id"], item["exitCode"], item["code"])
        artifact = output / "negative" / item["id"]
        build_row = summarize(invoke(ROOT, "build", *args, "--backend", "cil", "--out", artifact),
                              item["id"], item["exitCode"], item["code"])
        published = artifact.exists()
        rows.append(dict(build_row, kind="negative", validated=validation["passed"], published=published,
                         passed=build_row["passed"] and validation["passed"] and not published))
    approved = input_args(folder, manifest, manifest["positive"][0])
    path = output / "bad-contract-hash"
    result = invoke(ROOT, "build", *approved[:-1], "0"*64, "--backend", "cil", "--out", path)
    row = summarize(result, "bad_contract_hash", 3, "AIR3001")
    rows.append(dict(row, kind="fault", published=path.exists(), passed=row["passed"] and not path.exists()))
    return rows


def expanded(folder, manifest, output):
    entry = manifest["expanded"]
    run = invoke(ROOT, "conformance", *input_args(folder, manifest, entry), "--cases", folder / entry["cases"],
                 "--approved-cases-sha256", manifest["sha256"][entry["cases"]], "--out", output / "expanded")
    row = summarize(run, "expanded_conformance", 0)
    if row["passed"]:
        receipt = json.loads((output / "expanded/conformance.json").read_bytes())
        expected = json.loads((folder / entry["cases"]).read_bytes())
        claims = {case["caseId"]: case for case in receipt["cases"]}
        mismatches = [case["caseId"] for case in expected if case["caseId"] not in claims or
                      any(claims[case["caseId"]][arm] != case["expected"] for arm in ("csharp", "cil", "reference"))]
        row.update(cases=len(expected), mismatches=mismatches, passed=not mismatches and len(claims) == len(expected))
        for backend in ("csharp", "cil"):
            verify_receipt(output / "expanded" / backend)
    return [row]


def reproducible(folder, manifest, output):
    args = input_args(folder, manifest, manifest["expanded"])
    observations = []
    for index in range(1, 4):
        destination = output / f"rebuild-{index}"
        rc, body, _ = invoke(ROOT, "build", *args, "--backend", "csharp", "--out", destination)
        if rc:
            raise RuntimeError(body)
        receipt = verify_receipt(destination)
        observations.append(dict(ir=receipt["ir"]["canonicalSha256"],
                                 source=digest((destination / "generated.cs").read_bytes())))
    return [dict(id="three_rebuilds", observations=observations, passed=all(x == observations[0] for x in observations))]


def faults(folder, manifest, output):
    shadow = output / "fault-checkout"
    for relative in (CLI_REL, RUNNER_REL):
        shutil.copytree(ROOT / relative, shadow / relative)
    for name in ("dotnet-tools.json", "global.json"):
        shutil.copyfile(ROOT / name, shadow / name)
    initial = manifest["positive"][0]
    args = input_args(folder, manifest, initial)
    failed_build = output / "unrestored-tool"
    row = summarize(invoke(shadow, "build", *args, "--backend", "cil", "--out", failed_build),
                    "missing_ilverify", 4, "AIR4002")
    rows = [dict(row, published=failed_build.exists(), passed=row["passed"] and not failed_build.exists())]

    # Restore the exact same verifier in the private test checkout from the already acquired package.
    package = ROOT / ".tooling/nuget/packages/dotnet-ilverify/10.0.16"
    sources = shadow / "packages"
    sources.mkdir()
    shutil.copyfile(package / "dotnet-ilverify.10.0.16.nupkg", sources / "dotnet-ilverify.10.0.16.nupkg")
    restore_env = dict(ENV, DOTNET_CLI_HOME=str(shadow / ".tooling/dotnet"),
                       NUGET_PACKAGES=str(shadow / ".tooling/nuget/packages"),
                       DOTNET_GENERATE_ASPNET_CERTIFICATE="false", DOTNET_CLI_TELEMETRY_OPTOUT="1")
    config = shadow / "NuGet.Config"
    config.write_text('<?xml version="1.0"?><configuration><packageSources><clear/>'
                      '<add key="offline" value="packages"/></packageSources></configuration>', encoding="utf-8")
    subprocess.run(["dotnet", "tool", "restore", "--configfile", config], cwd=shadow, env=restore_env,
                   capture_output=True, check=True, timeout=60)

    script = (ROOT / "scripts/run-isolated.sh").read_text(encoding="utf-8")
    delimiter = 'sandbox_module="$RUNTIME_DIRECTORY/module.dll"'
    if script.count(delimiter) != 1:
        raise RuntimeError("The test-only timeout injection no longer matches the runner.")
    inject = '''printf 'started' > "${BASH_SOURCE[0]%/*}/timeout-start"
/usr/bin/sleep 4
printf 'finished' > "${BASH_SOURCE[0]%/*}/timeout-finish"
'''
    scripts = shadow / "scripts"
    scripts.mkdir()
    (scripts / "run-isolated.sh").write_text(script.replace(delimiter, inject + delimiter),
                                             encoding="utf-8", newline="\n")
    bad_output = output / "timed-out"
    item = manifest["expanded"]
    result = invoke(shadow, "conformance", *input_args(folder, manifest, item),
                    "--cases", folder / item["cases"], "--approved-cases-sha256", manifest["sha256"][item["cases"]],
                    "--out", bad_output)
    row = summarize(result, "isolated_timeout", 5, "AIR5002")
    begun, finished = (scripts / "timeout-start").exists(), (scripts / "timeout-finish").exists()
    rows.append(dict(row, enteredBoundedUnit=begun, completedDelay=finished,
                     published=bad_output.exists(), passed=row["passed"] and begun and not finished and not bad_output.exists()))
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--phase", choices=["all", "gates", "diff", "repro", "faults", "prepare"], default="all")
    parser.add_argument("--freeze", action="store_true", help="Write the reviewable preregistration once.")
    args = parser.parse_args()
    output = new_run(args.output)
    folder = output / "corpus"
    manifest = build(folder)
    if args.freeze:
        with FROZEN.open("xb") as stream:
            stream.write(json_bytes(manifest))
    frozen = json.loads(FROZEN.read_bytes())
    if frozen != manifest:
        raise RuntimeError("Materialized corpus differs from the preregistered manifest.")
    actions = {"gates": gates, "diff": expanded, "repro": reproducible, "faults": faults}
    selected = actions if args.phase == "all" else {key: value for key, value in actions.items() if key == args.phase}
    for name, action in selected.items():
        rows = action(folder, frozen, output)
        (output / f"{name}.json").write_bytes(json_bytes(rows))
        failed = [row for row in rows if not row["passed"]]
        print(json.dumps(dict(phase=name, checks=len(rows), failed=failed)), flush=True)
        if failed:
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
