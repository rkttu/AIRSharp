$ErrorActionPreference = 'Stop'

$repo = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
$modelLock = (Get-Content -LiteralPath (Join-Path $PSScriptRoot 'protocol.json') -Raw | ConvertFrom-Json).model
$runtime = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'runtime-lock.json') -Raw | ConvertFrom-Json
$tools = Join-Path $repo '.tooling/local-study'
$null = New-Item -Path $tools -ItemType Directory -Force

function Assert-FileHash {
    param([string]$Path, [string]$Expected)
    if ((Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() -ne $Expected) {
        throw "SHA-256 mismatch: $Path"
    }
}

function Get-VerifiedFile {
    param([string]$Uri, [string]$Path, [string]$Expected)
    if (Test-Path -LiteralPath $Path -PathType Leaf) {
        Assert-FileHash $Path $Expected
        return
    }
    $partial = "$Path.part"
    curl.exe --fail --location --silent --show-error --retry 2 --output $partial $Uri
    if ($LASTEXITCODE -ne 0) { throw "Download failed: $Uri" }
    Assert-FileHash $partial $Expected
    Move-Item -LiteralPath $partial -Destination $Path
}

$model = Join-Path $tools $modelLock.file
$modelUri = "https://huggingface.co/$($modelLock.repository)/resolve/$($modelLock.revision)/$($modelLock.file)?download=true"
Get-VerifiedFile $modelUri $model $modelLock.sha256

$archive = Join-Path $tools ([IO.Path]::GetFileName(([uri]$runtime.package).AbsolutePath))
Get-VerifiedFile $runtime.package $archive $runtime.packageSha256
$server = Join-Path $repo $runtime.server
if (-not (Test-Path -LiteralPath $server -PathType Leaf)) {
    Expand-Archive -LiteralPath $archive -DestinationPath (Split-Path -Parent $server)
}
Assert-FileHash $server $runtime.serverSha256
[pscustomobject]@{ Model = $model; Server = $server }
