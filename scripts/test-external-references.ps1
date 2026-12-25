[CmdletBinding()]
param(
    [string] $Output,
    [switch] $IncludeRejections
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$fixtures = Join-Path $root 'specs/003-air-external-references/fixtures'
if (-not $Output) { $Output = Join-Path $root ('artifacts/external-003-' + [Guid]::NewGuid().ToString('N')) }
$Output = [IO.Path]::GetFullPath($Output)
$artifactRoot = [IO.Path]::GetFullPath((Join-Path $root 'artifacts')) + [IO.Path]::DirectorySeparatorChar
if (-not $Output.StartsWith($artifactRoot, [StringComparison]::OrdinalIgnoreCase) -or (Test-Path -LiteralPath $Output)) {
    throw 'Specify a new directory under AIRSharp/artifacts.'
}

function Invoke-Dotnet {
    & dotnet @args
    if ($LASTEXITCODE -ne 0) { throw "dotnet failed: $($args[0]) ($LASTEXITCODE)" }
}
function Write-Json([string] $Path, $Object) {
    ConvertTo-Json -InputObject $Object -Depth 30 | Set-Content -LiteralPath $Path -Encoding utf8NoBOM
}
function Get-Sha([string] $Path) {
    (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}
function Get-Asset([string] $Path, [bool] $Package) {
    $identity = [Reflection.AssemblyName]::GetAssemblyName($Path)
    $token = $identity.GetPublicKeyToken()
    $entry = [ordered]@{
        name = $identity.Name
        version = $identity.Version.ToString()
        culture = [string]$identity.CultureName
        publicKeyToken = if ($token) { [Convert]::ToHexString($token).ToLowerInvariant() } else { '' }
        sha256 = Get-Sha $Path
    }
    if ($Package) { $entry.package = $identity.Name }
    $entry
}

function Invoke-Case(
    [string] $Name, [string] $Assets, [string] $Manifest, [string] $Candidate = $airInput,
    [string] $Corpus = $cases, [int] $ExpectedStatus = 0, [string] $ExpectedCode = '', [string] $ExpectedMessage = ''
) {
    $destination = Join-Path $Output $Name
    $log = Join-Path $Output "$Name.cli.json"
    $result = & $air conformance-external $Candidate --contract $contract --approved-sha256 (Get-Sha $contract) `
        --external-contract $Manifest --approved-external-sha256 (Get-Sha $Manifest) --assets $Assets `
        --cases $Corpus --approved-cases-sha256 (Get-Sha $Corpus) --out $destination --json
    $status = $LASTEXITCODE
    $result | Set-Content -LiteralPath $log -Encoding utf8NoBOM
    $reply = $result | ConvertFrom-Json
    if ($status -ne $ExpectedStatus -or ($status -ne 0 -and
        ($reply.diagnostics[0].code -ne $ExpectedCode -or (Test-Path -LiteralPath $destination) -or
        -not $reply.diagnostics[0].message.Contains($ExpectedMessage, [StringComparison]::Ordinal)))) {
        throw "$Name expected status $ExpectedStatus $ExpectedCode, got $status. $result"
    }
    $message = if ($status -ne 0) { $reply.diagnostics[0].message } else { '' }
    [pscustomobject]@{ case = $Name; exitStatus = $status; diagnostic = $ExpectedCode; message = $message }
}

Push-Location $root
try {
    $env:DOTNET_CLI_HOME = Join-Path $root '.tooling/dotnet'
    $env:DOTNET_CLI_TELEMETRY_OPTOUT = '1'
    $env:DOTNET_GENERATE_ASPNET_CERTIFICATE = 'false'
    $env:NUGET_PACKAGES = Join-Path $Output 'packages'
    $env:AIRSHARP_ISOLATION = if ($IsWindows) { 'wsl-ubuntu' } else { 'linux-systemd' }
    $air = Join-Path $root "src/AIRSharp.Cli/bin/Release/net10.0/air$(if ($IsWindows) { '.exe' })"
    if (-not (Test-Path -LiteralPath $air)) { throw 'Build AIRSharp.sln in Release before running this fixture.' }

    $nuget = Join-Path $Output 'nuget-input'
    $dll = Join-Path $Output 'dll-input'
    $feed = Join-Path $nuget 'feed'
    New-Item -ItemType Directory -Path @($feed, $dll) | Out-Null
    $config = Join-Path $Output 'NuGet.Config'
    $escapedFeed = [Security.SecurityElement]::Escape($feed)
    "<configuration><packageSources><clear/><add key='airsharp-local-fixture' value='$escapedFeed'/></packageSources></configuration>" |
        Set-Content -LiteralPath $config -Encoding utf8NoBOM
    foreach ($fixture in 'Rates','Fees','FeeConsumer') {
        $projectDirectory = New-Item -ItemType Directory -Path (Join-Path $Output $fixture)
        Get-ChildItem -LiteralPath (Join-Path $fixtures $fixture) -File |
            Copy-Item -Destination $projectDirectory.FullName
    }
    foreach ($item in @(@('Rates','Company.Billing.Rates'), @('Fees','Company.Billing.Fees'))) {
        $project = Join-Path $Output "$($item[0])/$($item[1]).csproj"
        Invoke-Dotnet restore $project --configfile $config
        Invoke-Dotnet pack $project -c Release --no-restore --output $feed
        Copy-Item -LiteralPath (Join-Path $Output "$($item[0])/bin/Release/net10.0/$($item[1]).dll") -Destination $dll
    }
    $consumer = Join-Path $Output 'FeeConsumer/Consumer.csproj'
    Invoke-Dotnet restore $consumer --configfile $config
    Invoke-Dotnet restore $consumer --configfile $config --locked-mode
    $lock = Join-Path $nuget 'packages.lock.json'
    Copy-Item -LiteralPath (Join-Path $Output 'FeeConsumer/packages.lock.json') -Destination $lock

    $airInput = Join-Path $fixtures 'fee.air.json'
    $contract = Join-Path $fixtures 'fee.contract.json'
    $cases = Join-Path $fixtures 'fee.cases.json'
    $apis = Get-Content -Raw -LiteralPath (Join-Path $fixtures 'fee.apis.json') | ConvertFrom-Json -AsHashtable
    $base = [ordered]@{ schemaVersion = '0.2'; tfm = 'net10.0'; rid = 'linux-x64'; source = 'dll'; assets = @(); apis = $apis }
    $libraries = Get-ChildItem -LiteralPath $dll -Filter '*.dll' | Sort-Object Name
    $base.assets = @($libraries | ForEach-Object { Get-Asset $_.FullName $false })
    $dllManifest = Join-Path $Output 'dll.approval.json'
    Write-Json $dllManifest $base
    $base.source = 'nuget'
    $base.assets = @($libraries | ForEach-Object { Get-Asset $_.FullName $true })
    $base.lock = [ordered]@{ file = 'packages.lock.json'; sha256 = Get-Sha $lock
        root = 'Company.Billing.Fees'; version = '1.2.3'; feed = 'feed' }
    $packageManifest = Join-Path $Output 'nuget.approval.json'
    Write-Json $packageManifest $base

    $positive = @(
        Invoke-Case -Name 'dll' -Assets $dll -Manifest $dllManifest
        Invoke-Case -Name 'nuget' -Assets $nuget -Manifest $packageManifest
    )
    foreach ($check in $positive) {
        $receipt = Get-Content -Raw -LiteralPath (Join-Path $Output "$($check.case)/conformance.json") | ConvertFrom-Json
        $feeCases = @($receipt.cases | Where-Object function -EQ total)
        if ($feeCases.Count -ne 2 -or $receipt.caseCount -ne 5) { throw 'Coverage was incomplete.' }
        foreach ($case in $feeCases) {
            $expected = if ($case.arguments[0] -eq 49999) { 51499 } else { 50000 }
            if ($case.reference.value -ne $expected -or $case.csharp.value -ne $expected -or $case.cil.value -ne $expected -or
                $case.referenceCalls[0].target.member -ne 'Apply') { throw "Unexpected fee receipt for $($case.caseId)" }
        }
        $dependency = 'Company.Billing.Rates.dll'
        $below = $feeCases | Where-Object caseId -EQ fee_below
        $expectedHash = Get-Sha (Join-Path $dll $dependency)
        if ($below.referenceCalls[0].loadedAssets.$dependency -ne $expectedHash -or
            $below.csharpLoadedAssets.$dependency -ne $expectedHash -or $below.cilLoadedAssets.$dependency -ne $expectedHash) {
            throw 'The three paths did not load the same locked transitive DLL.'
        }
        foreach ($backend in 'csharp','cil') {
            $build = Get-Content -Raw -LiteralPath (Join-Path $Output "$($check.case)/$backend/receipt.json") | ConvertFrom-Json
            $call = $build.calls | Where-Object export -EQ Total
            if ($build.phases.metadata -ne 'pass' -or $build.phases.ilVerify -ne 'pass' -or
                $build.phases.dependencyIlVerify -ne 'pass' -or $call.target.assembly -ne 'Company.Billing.Fees' -or
                $call.target.member -ne 'Apply' -or $call.target.signature -ne 'ii') {
                throw "$backend did not record verified IL and the exact fee call target."
            }
        }
    }

    if ($IncludeRejections) {
        . (Join-Path $PSScriptRoot 'test-external-rejections.ps1')
        Write-Json (Join-Path $Output 'negative.json') @(Test-ExternalRejections)
    }
    Write-Json (Join-Path $Output 'positive.json') $positive
    Write-Output $Output
}
finally {
    Pop-Location
}
exit 0
