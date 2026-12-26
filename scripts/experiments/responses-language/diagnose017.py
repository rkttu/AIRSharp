"""Offline check of the unchanged C# proposals rejected by the registered IL opcode list."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from design017 import ROOT, ROOT017, read, sha, write
from gate017 import score
from runtime import run
import gate017


def alternate_builder(folder):
    """Use Roslyn Debug emission with every registered IL check still active."""
    source = ROOT / "scripts/experiments/maintenance-scale/Build/Program.cs"
    program = source.read_text(encoding="utf8")
    release = "optimizationLevel: OptimizationLevel.Release"
    assert program.count(release) == 1
    folder.mkdir()
    (folder / "Program.cs").write_text(program.replace(release, "optimizationLevel: OptimizationLevel.Debug"),
                                       encoding="utf8", newline="\n")
    paths = (ROOT / "src").glob("AIRSharp.*/*.csproj")
    dependencies = {"AIRSharp.Backend.Cil", "AIRSharp.Encoding.Json", "AIRSharp.Verification"}
    references = [f'<ProjectReference Include="{p.as_posix()}" />' for p in paths if p.stem in dependencies]
    references += [f'<Reference Include="{name}" HintPath="$(MSBuildToolsPath)/Roslyn/bincore/{name}.dll" />'
                   for name in ("Microsoft.CodeAnalysis", "Microsoft.CodeAnalysis.CSharp")]
    project = folder / "DebugEmit.csproj"
    project.write_text('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>Exe</OutputType>'
        '<TargetFramework>net10.0</TargetFramework><ImplicitUsings>enable</ImplicitUsings></PropertyGroup>'
        '<ItemGroup>' + "".join(references) + '</ItemGroup></Project>', encoding="utf8")
    assembly = folder / "bin/Release/net10.0/DebugEmit.dll"
    compilation = run(["dotnet", "build", str(project), "-c", "Release"], timeout=50)
    write(folder / "build.json", compilation)
    if compilation["exit"]:
        raise ValueError("Failed to build the separate diagnostic compiler")

    def compile_same(arm, program, contract, output):
        assert arm == "cs"
        return run(["dotnet", str(assembly), "cs", str(program), str(contract), sha(contract), str(output)])
    return compile_same


def diagnosed(out):
    live = ROOT017 / "live"
    ledger = read(live / "ledger.json")
    cases = []
    for pair in ledger["pairs"]:
        for entry in pair["arms"]["cs"]:
            if entry["verdict"].get("reason") != "build":
                continue
            path = live / entry["path"]
            errors = {r["build"]["stderr"].strip() for f in path.rglob("verification.json")
                      if (r := read(f))["reason"] == "build"}
            if not errors or any(not e.startswith("IL opcode") for e in errors):
                continue
            cases.append((pair["row"], path, errors))
    out.mkdir(parents=True)
    compiler = alternate_builder(out / "builder") if cases else None
    rows = []
    with ThreadPoolExecutor(max_workers=1) as builder:
        for row, path, errors in cases:
            folder = out / row["id"] / path.name
            folder.mkdir(parents=True)
            response = path / "response.txt"
            with patch.object(gate017, "compile_module", compiler):
                result = score(row, "cs", response.read_text(encoding="utf8"), folder, builder)
            rows.append(dict(id=row["id"], attempt=path.name, sourceResponseSHA256=sha(response),
                             registeredErrors=sorted(errors), debugReplay=result))
    write(out / "results.json", rows)
    print(f"Separate C# Debug emission probe: {sum(p['debugReplay']['ok'] for p in rows)}/{len(rows)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    diagnosed(parser.parse_args().output)
