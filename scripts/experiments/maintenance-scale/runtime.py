"""Compile and check real CLR modules under the AIRSharp WSL isolation boundary."""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
import time

from corpus import HERE, ROOT, SCALES, TARGET, profile, read, sha, write

BUILD = HERE / "Build/bin/Release/net10.0/Build.dll"
GUEST = HERE / "Guest/bin/Release/net10.0"
ISOLATION = ROOT / "scripts/run-isolated.sh"


def run(args, timeout=35):
    start = time.perf_counter()
    try:
        proc = subprocess.run(args, cwd=ROOT, capture_output=True, timeout=timeout)
        code, out, err = proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as e:
        code, out, err = 124, e.stdout or b"", e.stderr or b""
    return dict(exit=code, stdout=out.decode("utf8", "replace"), stderr=err.decode("utf8", "replace"),
                seconds=time.perf_counter()-start)


def wsl(path):
    p = path.resolve()
    return f"/mnt/{p.drive[0].lower()}/{p.as_posix()[3:]}"


def compile_module(mode, source, contract, out):
    out.parent.mkdir(parents=True, exist_ok=True)
    return run(["dotnet", str(BUILD), mode, str(source), str(contract), sha(contract), str(out)])


def isolated(module, cases):
    payload = [{k: r[k] for k in ("method", "args")} for r in cases]
    encoded = base64.b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode()
    result = run(["wsl.exe", "-d", "Ubuntu", "--exec", "/bin/bash", wsl(ISOLATION), wsl(GUEST),
                  wsl(module), "batch", encoded])
    try:
        actual = json.loads(result["stdout"])
        if type(actual) is not list or len(actual) != len(cases):
            raise ValueError("Unexpected result shape")
    except ValueError:
        actual = [None] * len(cases)
    differences = [dict(case=i+1, **r, actual=a) for i, (r, a) in enumerate(zip(cases, actual, strict=True))
                   if json.dumps(a, sort_keys=True) != json.dumps(r["expected"], sort_keys=True)]
    return dict(call=result, count=len(cases), matched=len(cases)-len(differences),
                ok=result["exit"] == 0 and not differences, differences=differences, actual=actual)


def build_and_check(mode, source, contract, cases, out):
    build = compile_module(mode, source, contract, out)
    result = dict(build=build, ok=False)
    if build["exit"] == 0:
        result["dllSha256"] = sha(out)
        result["isolation"] = isolated(out, cases)
        result["ok"] = result["isolation"]["ok"]
    return result


def files(base, scale, name):
    zone = base / f"scale-{scale}"
    stem = "rules_" + hashlib.sha256(name.encode()).hexdigest()[:10]
    return dict(air=zone/"air"/(stem+".air.json"), cs=zone/"cs"/(stem+".cs"),
                contract=zone/"air"/(stem+".contract.json"), oracle=zone/"oracle"/(name+".json"))


def baseline(base, workers):
    start = time.perf_counter()

    def check(item):
        scale, name, mode = item
        fs = files(base, scale, name)
        out = base/"proof"/f"scale-{scale}"/name/(mode+".dll")
        result = build_and_check(mode, fs[mode], fs["contract"], read(fs["oracle"]), out)
        write(out.with_suffix(".json"), result)
        return dict(scale=scale, profile=name, mode=mode, **result)

    runs = [(n, profile(i)["id"], lang) for n in SCALES for i in range(n) for lang in ("cs", "air")]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(check, runs))
    write(base/"baseline-results.json", dict(seconds=time.perf_counter()-start, runs=results))
    failures = [r for r in results if not r["ok"]]
    print(f"Baseline: {len(results)-len(failures)}/{len(results)} modules, "
          f"{sum(r.get('isolation', {}).get('matched', 0) for r in results)} cases", flush=True)
    if failures:
        print(json.dumps(failures[0], ensure_ascii=False)[:6500], flush=True)
        raise SystemExit(1)


def guards(base, scale, dialect):
    names = [TARGET] if scale == 1 else [profile(scale-2)["id"], profile(scale-1)["id"]]
    rows = []
    for name in names:
        module = base/"proof"/f"scale-{scale}"/name/(dialect+".dll")
        prior = read(module.with_suffix(".json"))
        stamp = sha(module)
        if stamp != prior["dllSha256"]:
            raise ValueError("Baseline DLL mutated")
        check = isolated(module, read(files(base, scale, name)["oracle"]))
        rows.append(dict(profile=name, inputSha256=stamp, **check))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    if args.smoke:
        for dialect in ("cs", "air"):
            receipt = isolated(args.base/f"smoke-{dialect}.dll", read(files(args.base, 1, TARGET)["oracle"]))
            print(dialect, receipt["matched"], receipt["count"], receipt["ok"], receipt["call"]["stderr"])
            if not receipt["ok"]:
                print(str(receipt["differences"][:2])[:2000], receipt["call"]["stdout"][:1000])
                raise SystemExit(1)
    else:
        baseline(args.base, args.workers)
