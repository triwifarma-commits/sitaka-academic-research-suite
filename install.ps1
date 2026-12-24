<#
.SYNOPSIS
    Automated Windows installer for Sitaka Academic Research Suite.
.EXAMPLE
    Invoke-WebRequest -Uri https://raw.githubusercontent.com/triwifarma-commits/sitaka-academic-research-suite/v1.3.1/install.ps1 -OutFile install.ps1
    powershell -ExecutionPolicy Bypass -File .\install.ps1
#>
[CmdletBinding()]
param(
    [switch]$Cli,
    [switch]$NoWizard,
    [string]$Ref = "",
    [string]$Sha256 = "",
    [switch]$Help
)

$ErrorActionPreference = "Stop"
$DefaultRef = "v1.3.1"

if ($Help) {
    Write-Host @"
Usage: .\install.ps1 [OPTIONS]
  -Cli            Use terminal setup wizard instead of the desktop GUI window
  -NoWizard       Install sitaka-research only without launching the Setup Wizard
  -Ref <ref>      Git release tag (v*), 40-char commit SHA, or branch name (default: $DefaultRef)
  -Sha256 <hex>   Optional 64-char SHA-256 checksum to verify the downloaded archive
  -Help           Show this help message
"@
    exit 0
}

if ($Ref) {
    if ($Ref.Contains("..") -or $Ref.StartsWith("/") -or $Ref.EndsWith("/") -or $Ref -notmatch '^[A-Za-z0-9._/-]+$') {
        throw "Invalid -Ref value: $Ref"
    }
}

$ExpectedSha256 = ""
if ($Sha256) {
    if ($Sha256 -notmatch '^[0-9a-fA-F]{64}$') {
        throw "Invalid -Sha256 value (expected 64 hex characters): $Sha256"
    }
    $ExpectedSha256 = $Sha256.ToLowerInvariant()
}

$EffectiveRef = if ($Ref) { $Ref } else { $DefaultRef }
if ($EffectiveRef -match '^[0-9a-fA-F]{40}$') {
    $ArchiveUrl = "https://github.com/triwifarma-commits/sitaka-academic-research-suite/archive/$EffectiveRef.zip"
} elseif ($EffectiveRef -match '^v') {
    $ArchiveUrl = "https://github.com/triwifarma-commits/sitaka-academic-research-suite/archive/refs/tags/$EffectiveRef.zip"
} else {
    $ArchiveUrl = "https://github.com/triwifarma-commits/sitaka-academic-research-suite/archive/refs/heads/$EffectiveRef.zip"
}

function Refresh-UserPath {
    foreach ($dir in @((Join-Path $env:USERPROFILE ".local\bin"), (Join-Path $env:USERPROFILE ".cargo\bin"))) {
        if ((Test-Path $dir) -and (($env:PATH -split ";") -notcontains $dir)) {
            $env:PATH = "$dir;$env:PATH"
        }
    }
}

Refresh-UserPath
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "[1/3] Installing Astral uv..." -ForegroundColor Cyan
    Invoke-RestMethod https://astral.sh/uv/install.ps1 | Invoke-Expression
    Refresh-UserPath
}

$RepoRoot = if ($MyInvocation.MyCommand.Path) { Split-Path -Parent $MyInvocation.MyCommand.Path } else { $null }
$UseLocalEditable = (-not $Ref) -and (-not $ExpectedSha256) -and $RepoRoot -and (Test-Path (Join-Path $RepoRoot "pyproject.toml"))

Write-Host "[2/3] Installing Sitaka Academic Research Suite..." -ForegroundColor Cyan
if ($UseLocalEditable) {
    & uv tool install --force --python ">=3.10" --editable $RepoRoot
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} elseif ($ExpectedSha256) {
    $TempArchive = Join-Path ([System.IO.Path]::GetTempPath()) ("sitaka-archive-" + [guid]::NewGuid().ToString("N") + ".zip")
    try {
        Invoke-WebRequest -Uri $ArchiveUrl -OutFile $TempArchive -UseBasicParsing
        $ActualSha256 = (Get-FileHash -Path $TempArchive -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($ActualSha256 -ne $ExpectedSha256) {
            throw "SHA-256 checksum mismatch for $ArchiveUrl (expected $ExpectedSha256, got $ActualSha256)"
        }
        & uv tool install --force --python ">=3.10" $TempArchive
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    } finally {
        if (Test-Path $TempArchive) {
            Remove-Item -Force $TempArchive -ErrorAction SilentlyContinue
        }
    }
} else {
    & uv tool install --force --python ">=3.10" $ArchiveUrl
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
Refresh-UserPath

if (-not $NoWizard) {
    Write-Host "[3/3] Opening Sitaka Setup Wizard..." -ForegroundColor Cyan
    $setupArgs = @("setup")
    if ($Cli) { $setupArgs += "--cli" }
    & sitaka-research @setupArgs
    exit $LASTEXITCODE
}

Write-Host "Installed! Run 'sitaka-research setup' anytime to configure Sitaka." -ForegroundColor Green
