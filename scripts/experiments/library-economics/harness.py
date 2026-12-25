"""Build through Roslyn or AIRSharp and verify the common protected .NET ABI under WSL."""
from base64 import b64encode
from datetime import datetime, UTC
from pathlib import Path
import json
import os
import re
import shutil
import subprocess
import time

from protocol import ROOT, HERE, TASKS, candidate, cases, document, entry, library_function, read, sha, write

AIR = ROOT / "src/AIRSharp.Cli/bin/Release/net10.0/air.exe"
RUNNER = ROOT / "src/AIRSharp.SandboxRunner/bin/Release/net10.0"
ISOLATION = ROOT / "scripts/run-isolated.sh"
LIB_NAME = "Company.Study.Credits"
ENV = dict(os.environ, DOTNET_CLI_HOME=str(ROOT / ".tooling/dotnet"),
           NUGET_PACKAGES=str(ROOT / ".tooling/nuget/packages"), DOTNET_CLI_UI_LANGUAGE="en-US",
           AIRSHARP_ISOLATION="wsl-ubuntu")
LIBRARY_CODE = """namespace Study.Shared;
public static class Credits
{
    public static int Credit(int amount, bool member)
        => !member ? 0 : amount >= 100000 ? 12000 : amount >= 60000 ? 6000 : 0;
}
"""
TARGET = """<TargetFramework>net10.0</TargetFramework>
    <Deterministic>true</Deterministic><CheckForOverflowUnderflow>true</CheckForOverflowUnderflow>
    <RestorePackagesWithLockFile>true</RestorePackagesWithLockFile><NuGetAudit>false</NuGetAudit>"""


def exec_cmd(args, *, cwd=ROOT, env=ENV, timeout=100):
    try:
        p = subprocess.run([str(arg) for arg in args], cwd=cwd, env=env, encoding="utf8", errors="replace",
                           capture_output=True, timeout=timeout)
        return dict(exit=p.returncode, stdout=p.stdout, stderr=p.stderr)
    except subprocess.TimeoutExpired as ex:
        return dict(exit=124, stdout=(ex.stdout or b"").decode("utf8","replace"), stderr="host timeout")


def must(out):
    if out["exit"]:
        raise RuntimeError(out)
    return out["stdout"]


def record(file, command, **opts):
    result = exec_cmd(command, **opts)
    write(file, result)
    return result


def project(package):
    item = f'<ItemGroup><PackageReference Include="{LIB_NAME}" Version="[1.0.0]" /></ItemGroup>' if package else ""
    return f"""<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>{TARGET}<AssemblyName>StudyCandidate</AssemblyName></PropertyGroup>
  {item}
</Project>
"""


def win(path):
    p = path.resolve()
    return "/mnt/" + p.drive[0].lower() + "/" + p.as_posix()[3:]


def isolated(dll, arguments, assets=None, method="Evaluate"):
    data = b64encode(json.dumps(arguments,separators=(",",":")).encode()).decode()
    args = ["wsl","-d","Ubuntu","--exec","/bin/bash",win(ISOLATION),win(RUNNER),win(dll),method,data]
    if assets:
        args += [win(assets),sha(assets / "assets.json")]
    result = exec_cmd(args, timeout=24)
    if result["exit"]:
        return None, {}, result
    try:
        value = json.loads(result["stdout"])
        if assets:
            return value["result"],value["loadedAssets"],None
        return value,{},None
    except (ValueError,KeyError,TypeError):
        return None,{},result


def prep(base):
    started = time.perf_counter()
    begin = datetime.now(UTC).isoformat()
    feed = base / "feed"
    feed.mkdir(parents=True)
    config = base / "NuGet.Config"
    config.write_text(f'<?xml version="1.0"?><configuration><packageSources><clear/><add key="study" value="{feed.as_posix()}"/></packageSources></configuration>',
                      encoding="utf8")
    package_project = base / "package/Credits.csproj"
    package_project.parent.mkdir()
    package_project.write_text(f"""<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup>{TARGET}
      <PackageId>{LIB_NAME}</PackageId><AssemblyName>{LIB_NAME}</AssemblyName><Version>1.0.0</Version>
      </PropertyGroup></Project>\n""",encoding="utf8")
    (package_project.parent / "Credit.cs").write_text(LIBRARY_CODE,encoding="utf8",newline="\n")
    nuget_env = dict(ENV,NUGET_PACKAGES=str(base / "nuget-cache"))
    must(record(base / "pack-restore.json",["dotnet","restore",package_project,"--configfile",config],env=nuget_env))
    must(record(base / "pack.json",["dotnet","pack",package_project,"-c","Release","--no-restore","-o",feed],env=nuget_env))
    asset = base / "assets"
    asset.mkdir()
    dll = asset / (LIB_NAME + ".dll")
    cache_dll = base / "nuget-cache" / LIB_NAME.lower() / "1.0.0/lib/net10.0" / dll.name

    for package in (False,True):
        ref = base / ("template-B" if package else "template-A")
        ref.mkdir()
        project_file = ref / "Candidate.csproj"
        project_file.write_text(project(package),encoding="utf8",newline="\n")
        (ref / "Entry.cs").write_text("namespace AIRSharp.Generated; public static class AirExports { }\n",encoding="utf8")
        must(record(ref / "restore.json",["dotnet","restore",project_file,"--configfile",config],env=nuget_env))
    shutil.copyfile(cache_dll,dll)
    write(asset / "assets.json",{dll.name:sha(dll)})
    package_seconds = time.perf_counter() - started

    library_started = time.perf_counter()
    lib = library_function()
    write(base / "library.air.json",document([lib]))
    write(base / "library.contract.json",document([lib],contract=True))
    must(record(base / "library-build.json",air("build",base / "library.air.json",base / "library.contract.json",
                   "--backend","cil","--out",base / "library-cil")))
    for reuse in (False,True):
        funcs = [entry({})] + ([lib] if reuse else [])
        write(base / ("linked.contract.json" if reuse else "direct.contract.json"),document(funcs,contract=True))
    for task in TASKS:
        for phase in ("new","edit"):
            corpus = cases(task,phase)
            write(base / f"{task}-{phase}-oracle.json",corpus)
            write(base / f"{task}-{phase}-cli.json",[{k:v for k,v in r.items() if k!="unchanged"} for r in corpus])

    a = base / "library-cil/module.dll"
    p = base / "package-probe"
    p.mkdir()
    source = ("public static int Evaluate(int amount, bool member, bool coupon)"
              " => Study.Shared.Credits.Credit(amount,member);")
    b = compile_cs(base,p,source,"B")
    if b is None:
        raise RuntimeError("NuGet probe failed")
    observations = []
    for amount, member, expected in [(59999,True,0),(60000,True,6000),
                                      (99999,True,6000),(100000,True,12000),(100000,False,0)]:
        managed,loaded,error = isolated(b,[amount,member,False],asset)
        air_value,_,air_error = isolated(a,[amount,member],method="Credit")
        if managed != {"value":expected} or air_value != managed or loaded != read(asset / "assets.json") or error or air_error:
            raise RuntimeError("The two libraries disagree with their approved API.")
        observations.append(dict(amount=amount,member=member,expected=expected,nuget=managed,air=air_value,loaded=loaded))
    write(base / "library-probe.json",observations)
    for bad in ("(credit amount member) extra","(credit amount)","(credit amount member coupon)","(credit 2147483648 member)"):
        try:
            candidate(bad,"E",lib)
        except ValueError:
            continue
        raise RuntimeError("Decoder accepted malformed input")
    sample = candidate("(credit amount member)","E",lib)
    if sample != candidate("(credit amount member)","E",lib):
        raise RuntimeError("The experimental decoder is unstable.")
    write(base / "prepare.json",dict(started=begin,packageBuildSeconds=package_seconds,
          airBuildAndCombinedVerificationSeconds=time.perf_counter()-library_started,wallSeconds=time.perf_counter()-started))


def air(action, source, contract, *args):
    return [AIR,action,source,"--contract",contract,"--approved-sha256",sha(contract),*args,"--json"]


def compile_cs(base, path, response, arm):
    work = path / "cs"
    work.mkdir()
    seed = base / f"template-{arm}"
    for name in ("Candidate.csproj","packages.lock.json"):
        shutil.copyfile(seed / name,work / name)
    (work / "Entry.cs").write_text("namespace AIRSharp.Generated;\npublic static class AirExports\n{\n"
                                  +response+"\n}\n",encoding="utf8",newline="\n")
    project_file = work / "Candidate.csproj"
    env = dict(ENV,NUGET_PACKAGES=str(base / "nuget-cache"))
    restore = record(path / "restore.json",["dotnet","restore",project_file,"--configfile",base/"NuGet.Config",
                                             "--locked-mode"],env=env)
    if restore["exit"]:
        return None
    compiled = record(path / "build.json",["dotnet","build",project_file,"-c","Release","--no-restore"],env=env)
    return work / "bin/Release/net10.0/StudyCandidate.dll" if compiled["exit"] == 0 else None


def statically_inspect(base,path,dll,arm):
    result = record(path/"ilspy-cli.json",["ilspycmd","--disable-updatecheck","-il",dll])
    if result["exit"]:
        return False
    il = result["stdout"]
    (path/"actual.il").write_text(il,encoding="utf8",newline="\n")
    # The ABI ultimately gates in SandboxRunner. These independent checks also require library call sites.
    calls = re.findall(r"(?m)^\s*IL_[\da-f]+:\s+call\s+[^\n]*::Credit\(",il)
    check = bool(calls) if arm in "BDE" else not calls
    return check and "AIRSharp.Generated.AirExports" in il and "Evaluate (" in il


def score(base,path,response,trial,phase):
    timing = time.perf_counter()
    arm,task = trial["arm"],trial["task"]
    output = dict(passed=False, cases=0, matches=0)
    contract = base/("linked.contract.json" if arm in "DE" else "direct.contract.json")
    if arm in "AB":
        dll = compile_cs(base,path,response,arm)
    else:
        try:
            lib = read(base/"library.air.json")["functions"][0]
            program = candidate(response,arm,lib)
        except (ValueError,TypeError,KeyError,RecursionError) as exc:
            return dict(output,failure=f"shape: {exc}",seconds=time.perf_counter()-timing)
        source = path/"candidate.air.json"
        write(source,program)
        result = record(path/"build.json",air("build",source,contract,"--backend","cil","--out",path/"cil"))
        dll = path/"cil/module.dll" if result["exit"]==0 else None
    if dll is None:
        return dict(output,failure="build or approval",seconds=time.perf_counter()-timing)
    if not statically_inspect(base,path,dll,arm):
        return dict(output,failure="public ABI or mandatory library call",seconds=time.perf_counter()-timing)

    rows = []
    data = read(base/f"{task}-{phase}-oracle.json")
    assets = base/"assets" if arm=="B" else None
    expected_assets = read(assets/"assets.json") if assets else {}
    for case in data:
        observed,loaded,error = isolated(dll,case["arguments"],assets)
        needs_call = assets and 0 < case["arguments"][0] <= 2_000_000_000 and case["arguments"][1]
        match = observed == case["expected"] and (not needs_call or loaded == expected_assets)
        rows.append(dict(**case,observed=observed,passed=match,loadedAssets=loaded,error=error))
    write(path/"observations.json",rows)
    output.update(cases=len(rows),matches=sum(row["passed"] for row in rows),
        unchangedMatches=sum(row["passed"] and row["unchanged"] for row in rows),
        unchangedCases=sum(row["unchanged"] for row in rows),dllSha256=sha(dll))
    output["passed"] = output["cases"] == output["matches"]
    if not output["passed"]:
        output["failure"] = "runner" if any(row["error"] is not None for row in rows) else "behavior"
    return dict(output,seconds=time.perf_counter()-timing)
