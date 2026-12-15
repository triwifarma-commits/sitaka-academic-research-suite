<#
.SYNOPSIS
    1-line Windows installer for Sitaka Academic Research Suite.
.EXAMPLE
    irm https://raw.githubusercontent.com/triwifarma-commits/sitaka-academic-research-suite/main/install.ps1 | iex
#>
[CmdletBinding()]
param(
    [switch]$Cli,
    [switch]$NoWizard,
    [string]$Ref = "",
    [switch]$Help
)

$ErrorActionPreference = "Stop"

if ($Help) {
    Write-Host @"
Usage: .\install.ps1 [OPTIONS]
  -Cli          Use terminal setup wizard instead of the desktop GUI window
  -NoWizard     Install sitaka-research only without launching the Setup Wizard
  -Ref <ref>    Optional git tag or 40-char commit SHA (defaults to main archive)
  -Help         Show this help message
"@
    exit 0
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

$ArchiveUrl = "https://github.com/triwifarma-commits/sitaka-academic-research-suite/archive/refs/heads/main.zip"
if ($Ref) {
    if ($Ref.Contains("..") -or $Ref -notmatch '^[A-Za-z0-9._/-]+$') {
        throw "Invalid -Ref value: $Ref"
    }
    if ($Ref -match '^[0-9a-fA-F]{40}$') {
        $ArchiveUrl = "https://github.com/triwifarma-commits/sitaka-academic-research-suite/archive/$Ref.zip"
    } else {
        $ArchiveUrl = "https://github.com/triwifarma-commits/sitaka-academic-research-suite/archive/refs/tags/$Ref.zip"
    }
}

$RepoRoot = if ($MyInvocation.MyCommand.Path) { Split-Path -Parent $MyInvocation.MyCommand.Path } else { $null }
$SourceSpec = if (-not $Ref -and $RepoRoot -and (Test-Path (Join-Path $RepoRoot "pyproject.toml"))) { $RepoRoot } else { $ArchiveUrl }

Write-Host "[2/3] Installing Sitaka Academic Research Suite..." -ForegroundColor Cyan
if ($SourceSpec -eq $RepoRoot) {
    & uv tool install --force --python ">=3.10" --editable $RepoRoot
} else {
    & uv tool install --force --python ">=3.10" $SourceSpec
}
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Refresh-UserPath

if (-not $NoWizard) {
    Write-Host "[3/3] Opening Sitaka Setup Wizard..." -ForegroundColor Cyan
    $setupArgs = @("setup")
    if ($Cli) { $setupArgs += "--cli" }
    & sitaka-research @setupArgs
    exit $LASTEXITCODE
}

Write-Host "Installed! Run 'sitaka-research setup' anytime to configure Sitaka." -ForegroundColor Green
