param([string] $Base = 'artifacts/structured-011-new')

$ErrorActionPreference = 'Stop'
$env:AIRSHARP_ISOLATION = 'wsl-ubuntu'
$env:DOTNET_CLI_HOME = Join-Path $PWD '.tooling/dotnet'
$env:NUGET_PACKAGES = Join-Path $PWD '.tooling/nuget/packages'
$contract = 'specs/011-structured-air-maintenance/fixtures/baseline.contract.json'
$hash = (Get-FileHash $contract -Algorithm SHA256).Hash.ToLowerInvariant()
& ./src/AIRSharp.Cli/bin/Release/net10.0/air.exe build "$Base/stage-4/candidate.air.json" --contract $contract --approved-sha256 $hash --backend cil --out "$Base/app-policy" --json
if ($LASTEXITCODE) { exit $LASTEXITCODE }
python -B scripts/experiments/structured-maintenance/quote.py $Base "$Base/app-policy/module.dll"
if ($LASTEXITCODE) { exit $LASTEXITCODE }
New-Item -ItemType Directory "$Base/qa" | Out-Null
foreach ($mode in 'conversation', 'speckit') {
    node scripts/experiments/quote-app/browser-test.mjs "$Base/apps/$mode/prior" "$Base/apps/$mode/current" "$Base/qa/$mode" 3 "$Base/browser-cases.json"
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
}
$env:PYTHONPATH = Join-Path $PWD 'artifacts/quote-app-009/pdf-tools'
$env:PYTHONUTF8 = '1'
foreach ($mode in 'conversation', 'speckit') {
    & ./.tooling/specify/Scripts/python.exe -B scripts/experiments/structured-maintenance/print_check.py "$Base/qa/$mode"
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
}
