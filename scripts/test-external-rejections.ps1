function Test-ExternalRejections {
    $rejections = Join-Path $Output 'rejections'
    New-Item -ItemType Directory -Path $rejections | Out-Null

    function New-Copy([string] $Name, [string] $From) {
        $copy = Join-Path $rejections $Name
        Copy-Item -LiteralPath $From -Destination $copy -Recurse
        $copy
    }

    function Change-Json([string] $Name, [string] $From, [scriptblock] $Change) {
        $path = Join-Path $rejections "$Name.json"
        $data = Get-Content -Raw -LiteralPath $From | ConvertFrom-Json -AsHashtable
        & $Change $data
        Write-Json $path $data
        $path
    }

    function New-VariantLibrary([string] $Name, [string] $ApplyBody, [string] $Helpers) {
        $directory = New-Copy $Name $dll
        $project = Join-Path $directory 'Variant.csproj'
        @'
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <AssemblyName>Company.Billing.Fees</AssemblyName>
    <Version>1.2.3</Version>
    <NuGetAudit>false</NuGetAudit>
  </PropertyGroup>
</Project>
'@ | Set-Content -LiteralPath $project -Encoding utf8NoBOM
        @"
namespace Company.Billing.Fees;

public static class FeePolicy
{
    public static int Apply(int amount) => $ApplyBody;
    public static bool IsWaived(bool enabled, int amount) => enabled;
    public static int OverflowCheck(int amount) => checked(amount + 1500);
    $Helpers
}
"@ | Set-Content -LiteralPath (Join-Path $directory 'Variant.cs') -Encoding utf8NoBOM
        Invoke-Dotnet restore $project --configfile $config | Out-Host
        Invoke-Dotnet build $project -c Release --no-restore | Out-Host
        $library = Join-Path $directory 'Company.Billing.Fees.dll'
        Copy-Item -LiteralPath (Join-Path $directory 'bin/Release/net10.0/Company.Billing.Fees.dll') -Destination $library -Force
        $approvalFile = Change-Json "$Name-approval" $dllManifest {
            param($json)
            $json.assets[0] = Get-Asset $library $false
        }
        [pscustomobject]@{ directory = $directory; manifest = $approvalFile }
    }

    $tampered = New-Copy 'tamper-dll' $dll
    $candidateDll = Join-Path $tampered 'Company.Billing.Fees.dll'
    $bytes = [IO.File]::ReadAllBytes($candidateDll)
    $bytes[-1] = $bytes[-1] -bxor 1
    [IO.File]::WriteAllBytes($candidateDll, $bytes)
    Invoke-Case 'reject-dll-hash' $tampered $dllManifest -ExpectedStatus 3 -ExpectedCode AIR3001

    $missing = New-Copy 'missing-dll' $dll
    Remove-Item -LiteralPath (Join-Path $missing 'Company.Billing.Rates.dll')
    Invoke-Case 'reject-missing-transitive-dll' $missing $dllManifest -ExpectedStatus 3 -ExpectedCode AIR3004

    $collision = Change-Json 'collision' $dllManifest { param($json) $json.assets += $json.assets[1] }
    Invoke-Case 'reject-dependency-collision' $dll $collision -ExpectedStatus 3 -ExpectedCode AIR3004
    $identity = Change-Json 'identity' $dllManifest { param($json) $json.assets[0].version = '9.0.0.0' }
    Invoke-Case 'reject-dll-identity' $dll $identity -ExpectedStatus 3 -ExpectedCode AIR3004 -ExpectedMessage 'Assembly identity differs'
    $omitted = Change-Json 'omitted' $dllManifest { param($json) $json.assets = @($json.assets[0]) }
    Invoke-Case 'reject-dll-unlocked-transitive-edge' $dll $omitted -ExpectedStatus 3 -ExpectedCode AIR3005 -ExpectedMessage 'Company.Billing.Rates'

    $missingPackage = New-Copy 'missing-package' $nuget
    Remove-Item -LiteralPath (Join-Path $missingPackage 'feed/Company.Billing.Rates.2.1.0.nupkg')
    Invoke-Case 'reject-missing-transitive-package' $missingPackage $packageManifest -ExpectedStatus 3 -ExpectedCode AIR3004

    $tamperedFeed = New-Copy 'tamper-package' $nuget
    $package = Join-Path $tamperedFeed 'feed/Company.Billing.Rates.2.1.0.nupkg'
    [IO.File]::AppendAllText($package, 'changed')
    Invoke-Case 'reject-package-hash' $tamperedFeed $packageManifest -ExpectedStatus 3 -ExpectedCode AIR3004

    $brokenLock = New-Copy 'broken-lock' $nuget
    $lockFile = Join-Path $brokenLock 'packages.lock.json'
    $changed = Get-Content -Raw -LiteralPath $lockFile | ConvertFrom-Json -AsHashtable
    [void]$changed.dependencies.'net10.0'.Remove('Company.Billing.Rates')
    Write-Json $lockFile $changed
    Invoke-Case 'reject-lock-hash' $brokenLock $packageManifest -ExpectedStatus 3 -ExpectedCode AIR3001
    $rehashed = Change-Json 'rehash-lock' $packageManifest { param($json) $json.lock.sha256 = Get-Sha $lockFile }
    Invoke-Case 'reject-lock-missing-graph-node' $brokenLock $rehashed -ExpectedStatus 3 -ExpectedCode AIR3004

    $unknown = Change-Json 'unknown-api' $airInput { param($json) $json.functions[0].body.api = 'other' }
    Invoke-Case 'reject-unapproved-api' $dll $dllManifest -Candidate $unknown -ExpectedStatus 3 -ExpectedCode AIR3004
    $undeclared = Change-Json 'unknown-alias' $airInput { param($json) $json.references = @('other') }
    Invoke-Case 'reject-unapproved-alias' $dll $dllManifest -Candidate $undeclared -ExpectedStatus 3 -ExpectedCode AIR3004

    # FeePolicy has a bool overload. Supplying that type does not widen approval of Apply(int).
    $overload = Change-Json 'overload' $airInput {
        param($json)
        $json.functions[0].body.args = @(@{ id = 'wrong'; op = 'const'; type = 'bool'; value = $true })
    }
    Invoke-Case 'reject-unapproved-overload' $dll $dllManifest -Candidate $overload -ExpectedStatus 2 -ExpectedCode AIR2001
    $wrongSignature = Change-Json 'wrong-signature' $dllManifest {
        param($json) $json.apis[0].parameters = @('i32','i32')
    }
    $twoArgs = Change-Json 'two-args' $airInput {
        param($json)
        $json.functions[0].body.args += @{ id = 'extra'; op = 'const'; type = 'i32'; value = 0 }
    }
    Invoke-Case 'reject-missing-approved-signature' $dll $wrongSignature -Candidate $twoArgs -ExpectedStatus 3 -ExpectedCode AIR3005

    $effects = Change-Json 'effects' $dllManifest { param($json) $json.apis[0].effects = @('time') }
    Invoke-Case 'reject-declared-effect' $dll $effects -ExpectedStatus 3 -ExpectedCode AIR3004
    $effectful = New-VariantLibrary 'effectful' 'System.Environment.TickCount' ''
    Invoke-Case 'reject-environment-effect' $effectful.directory $effectful.manifest -ExpectedStatus 3 -ExpectedCode AIR3005

    $failure = Change-Json 'undeclared-overflow' $dllManifest { param($json) $json.apis[2].failures = @() }
    Invoke-Case 'reject-unapproved-overflow' $dll $failure -ExpectedStatus 3 -ExpectedCode AIR3005 -ExpectedMessage 'unapproved failure'

    $wrongValue = Change-Json 'wrong-expected-value' $cases { param($json) $json[0].expected.value = 42 }
    Invoke-Case 'reject-oracle-mismatch' $dll $dllManifest -Corpus $wrongValue -ExpectedStatus 5 -ExpectedCode AIR5001

    $isolation = $env:AIRSHARP_ISOLATION
    try {
        $env:AIRSHARP_ISOLATION = 'disabled-for-test'
        Invoke-Case 'reject-missing-isolation' $dll $dllManifest -ExpectedStatus 5 -ExpectedCode AIR5002 -ExpectedMessage 'No verified isolated assembly runner'
    }
    finally {
        $env:AIRSHARP_ISOLATION = $isolation
    }

    # An acyclic pure call graph can still exhaust wall time. The leaf returns zero for the fee input.
    $methods = @('private static int Delay0(int input) => input == int.MinValue ? 1 : 0;')
    foreach ($index in 1..45) {
        $previous = $index - 1
        $methods += "private static int Delay$index(int input) => checked(Delay$previous(input) + Delay$previous(input));"
    }
    $slow = New-VariantLibrary 'slow' 'Delay45(amount)' ($methods -join [Environment]::NewLine)
    Invoke-Case 'reject-sandbox-timeout' $slow.directory $slow.manifest -ExpectedStatus 5 -ExpectedCode AIR5002 -ExpectedMessage 'two-second runtime limit'

    $legacy = & $air validate $airInput --contract $contract --approved-sha256 (Get-Sha $contract) --json
    $legacyStatus = $LASTEXITCODE
    $legacyDiagnostic = ($legacy | ConvertFrom-Json).diagnostics[0]
    if ($legacyStatus -ne 2 -or $legacyDiagnostic.code -ne 'AIR1001') { throw 'AIR 0.1 unexpectedly accepted AIR 0.2.' }
    [pscustomobject]@{ case = 'reject-external-candidate-in-v01'; exitStatus = $legacyStatus
        diagnostic = $legacyDiagnostic.code; message = $legacyDiagnostic.message }
}
