<#
.SYNOPSIS
    Audited 6-step multi-platform Windows installer for Sitaka Academic Research Suite.
.DESCRIPTION
    Step 0: Preflight check (Python >= 3.10, venv, git, uv/uvx, flags, repo assets)
    Step 1: Virtualenv (.venv) & editable package install (optional -Dev)
    Step 2: Optional global CLI registration via 'uv tool install --editable' (-Global / -NoGlobal)
    Step 3: Strict platform validation & stage-and-swap idempotent skill copy
    Step 4: Sync .env (--sync-env) & launch 4-stage setup_wizard.py (unless -SkipWizard)
    Step 5: Auto-doctor verification & final summary
#>
[CmdletBinding()]
param(
    [switch]$Dev,
    [switch]$SkipWizard,
    [switch]$Reconfigure,
    [switch]$Global,
    [switch]$NoGlobal,
    [string[]]$Platform = @(),
    [switch]$Check,
    [switch]$Help
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path

if ($Help) {
    Write-Host @"
Usage: .\install.ps1 [OPTIONS]
  -Dev                  Install optional dev dependencies (pytest, pytest-asyncio, build, ruff)
  -SkipWizard           Skip interactive 4-stage setup wizard
  -Reconfigure          Launch setup wizard in --reconfigure mode
  -Global               Register global 'sitaka-research' CLI via uv without prompting
  -NoGlobal             Skip global 'sitaka-research' CLI registration without prompting
  -Platform <choices>   Platform choices (1-11, 0=cli, 'auto', 'all', or names, comma-separated)
  -Check                Run non-destructive preflight checks and sitaka-research doctor
  -Help                 Show this help message
"@
    exit 0
}

if ($Global -and $NoGlobal) {
    Write-Error "Cannot specify both -Global and -NoGlobal."
    exit 1
}

function Invoke-Checked {
    param(
        [Parameter(Mandatory = $true)][string]$Exe,
        [string[]]$ArgList = @(),
        [string]$FailureMessage = "Command execution failed"
    )
    & $Exe @ArgList
    if ($LASTEXITCODE -ne 0) {
        Write-Error "$FailureMessage (exit code: $LASTEXITCODE)"
        exit $LASTEXITCODE
    }
}

function Test-PythonSupports310 {
    param(
        [Parameter(Mandatory = $true)][string]$Exe,
        [string[]]$Prefix = @()
    )
    $oldEAP = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $verOut = & $Exe @($Prefix + @("-c", "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}'); raise SystemExit(0 if sys.version_info >= (3, 10) else 1)")) 2>$null
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $oldEAP
    }
    if ($code -eq 0 -and $verOut) {
        return ($verOut | Select-Object -Last 1).ToString().Trim()
    }
    return $null
}

function Test-PythonVenvModule {
    param(
        [Parameter(Mandatory = $true)][string]$Exe,
        [string[]]$Prefix = @()
    )
    $oldEAP = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        & $Exe @($Prefix + @("-m", "venv", "--help")) *> $null
        return ($LASTEXITCODE -eq 0)
    } finally {
        $ErrorActionPreference = $oldEAP
    }
}

function Resolve-Python310 {
    $candidates = @(
        @{ Cmd = "python"; Prefix = @() },
        @{ Cmd = "py"; Prefix = @("-3") },
        @{ Cmd = "python3"; Prefix = @() }
    )
    foreach ($cand in $candidates) {
        $found = Get-Command $cand.Cmd -ErrorAction SilentlyContinue
        if (-not $found) { continue }
        $verStr = Test-PythonSupports310 -Exe $cand.Cmd -Prefix $cand.Prefix
        if ($verStr) {
            return @{ Cmd = $cand.Cmd; Prefix = $cand.Prefix; Version = $verStr; Source = $found.Source }
        }
    }
    return $null
}

function Get-DetectedPlatforms {
    $detected = New-Object System.Collections.Generic.List[string]
    if ((Test-Path (Join-Path $HOME ".gemini\config")) -or (Test-Path (Join-Path $HOME ".gemini\antigravity"))) {
        $detected.Add("antigravity")
    }
    if ((Test-Path (Join-Path $HOME ".hermes")) -or (Get-Command hermes -ErrorAction SilentlyContinue)) {
        $detected.Add("hermes")
    }
    if ((Test-Path (Join-Path $HOME ".claude")) -or (Test-Path (Join-Path $HOME ".claude.json")) -or (Get-Command claude -ErrorAction SilentlyContinue)) {
        $detected.Add("claude")
    }
    if ((Test-Path (Join-Path $HOME ".codex")) -or (Get-Command codex -ErrorAction SilentlyContinue)) {
        $detected.Add("codex")
    }
    if ((Test-Path (Join-Path $HOME ".cursor")) -or (Get-Command cursor -ErrorAction SilentlyContinue)) {
        $detected.Add("cursor")
    }
    if ((Test-Path (Join-Path $HOME ".codeium\windsurf")) -or (Get-Command windsurf -ErrorAction SilentlyContinue)) {
        $detected.Add("windsurf")
    }
    if ((Test-Path (Join-Path $HOME ".gemini\settings.json")) -or (Test-Path (Join-Path $HOME ".gemini\skills")) -or (Get-Command gemini -ErrorAction SilentlyContinue)) {
        $detected.Add("gemini")
    }
    if ((Test-Path (Join-Path $HOME ".config\opencode")) -or (Get-Command opencode -ErrorAction SilentlyContinue)) {
        $detected.Add("opencode")
    }
    if ((Test-Path (Join-Path $HOME ".copilot")) -or (Get-Command copilot -ErrorAction SilentlyContinue)) {
        $detected.Add("copilot")
    }
    $detected.Add("shared")
    return ,$detected.ToArray()
}

function Resolve-PlatformSelection {
    param(
        [Parameter(Mandatory = $true)][AllowEmptyString()][string]$RawChoice,
        [Parameter(Mandatory = $true)][System.Collections.IDictionary]$PlatformMap,
        [string[]]$DetectedKeys = @("shared")
    )
    $tokens = @($RawChoice.ToLower() -split '[,\s]+' | Where-Object { $_ -ne "" })
    if ($tokens.Count -eq 0) {
        return @{ Ok = $false; Error = "Platform choice cannot be empty." }
    }

    $selectedKeys = New-Object System.Collections.Generic.List[string]
    $standaloneOnly = $false
    $unknownTokens = New-Object System.Collections.Generic.List[string]

    foreach ($tok in $tokens) {
        switch ($tok) {
            { $_ -in @("1", "antigravity") } {
                if (-not $selectedKeys.Contains("antigravity")) { $selectedKeys.Add("antigravity") }
            }
            { $_ -in @("2", "hermes") } {
                if (-not $selectedKeys.Contains("hermes")) { $selectedKeys.Add("hermes") }
            }
            { $_ -in @("3", "claude", "claude-code") } {
                if (-not $selectedKeys.Contains("claude")) { $selectedKeys.Add("claude") }
            }
            { $_ -in @("4", "codex") } {
                if (-not $selectedKeys.Contains("codex")) { $selectedKeys.Add("codex") }
            }
            { $_ -in @("5", "shared", "agents", "shared-agents") } {
                if (-not $selectedKeys.Contains("shared")) { $selectedKeys.Add("shared") }
            }
            { $_ -in @("6", "cursor") } {
                if (-not $selectedKeys.Contains("cursor")) { $selectedKeys.Add("cursor") }
            }
            { $_ -in @("7", "windsurf") } {
                if (-not $selectedKeys.Contains("windsurf")) { $selectedKeys.Add("windsurf") }
            }
            { $_ -in @("8", "gemini", "gemini-cli") } {
                if (-not $selectedKeys.Contains("gemini")) { $selectedKeys.Add("gemini") }
            }
            { $_ -in @("9", "opencode") } {
                if (-not $selectedKeys.Contains("opencode")) { $selectedKeys.Add("opencode") }
            }
            { $_ -in @("10", "copilot", "github-copilot") } {
                if (-not $selectedKeys.Contains("copilot")) { $selectedKeys.Add("copilot") }
            }
            { $_ -in @("11", "all") } {
                foreach ($k in $PlatformMap.Keys) {
                    if (-not $selectedKeys.Contains($k)) { $selectedKeys.Add($k) }
                }
            }
            "auto" {
                foreach ($k in $DetectedKeys) {
                    if ($PlatformMap.Contains($k) -and -not $selectedKeys.Contains($k)) {
                        $selectedKeys.Add($k)
                    }
                }
            }
            { $_ -in @("0", "cli", "standalone") } {
                $standaloneOnly = $true
            }
            default {
                if (-not $unknownTokens.Contains($tok)) { $unknownTokens.Add($tok) }
            }
        }
    }

    if ($unknownTokens.Count -gt 0) {
        return @{
            Ok = $false
            Error = "Unknown platform choice(s): $($unknownTokens -join ', '). Valid values: 0-11, auto, all, cli, antigravity, hermes, claude, claude-code, codex, shared, cursor, windsurf, gemini, gemini-cli, opencode, copilot."
        }
    }
    if ($standaloneOnly -and $selectedKeys.Count -gt 0) {
        return @{
            Ok = $false
            Error = "Standalone CLI ('0'/'cli') cannot be combined with agent platform targets."
        }
    }
    return @{
        Ok = $true
        SelectedKeys = $selectedKeys
        StandaloneOnly = $standaloneOnly
    }
}

Write-Host "==================================================================" -ForegroundColor Cyan
Write-Host "  SITAKA ACADEMIC RESEARCH SUITE - 6-STEP INSTALLER (Windows)" -ForegroundColor Cyan
Write-Host "==================================================================" -ForegroundColor Cyan

# Step 0: Preflight Check
Write-Host "`n[Step 0/5] Preflight Check..." -ForegroundColor Yellow
$pyInfo = Resolve-Python310
if (-not $pyInfo) {
    Write-Error "Python 3.10+ not found (or only the Microsoft Store stub is present). Install Python 3.10+ from https://www.python.org/downloads/ and check 'Add Python to PATH'."
    exit 1
}

$requiredRepoFiles = @(
    (Join-Path $RepoRoot "pyproject.toml"),
    (Join-Path $RepoRoot "SKILL.md"),
    (Join-Path $RepoRoot "scripts\setup_wizard.py")
)
foreach ($reqFile in $requiredRepoFiles) {
    if (-not (Test-Path $reqFile -PathType Leaf)) {
        Write-Error "Required repository file missing: $reqFile"
        exit 1
    }
}

$hasVenvMod = Test-PythonVenvModule -Exe $pyInfo.Cmd -Prefix $pyInfo.Prefix
$gitCmd = Get-Command git -ErrorAction SilentlyContinue
$uvCmd = Get-Command uv -ErrorAction SilentlyContinue
$uvxCmd = Get-Command uvx -ErrorAction SilentlyContinue

Write-Host "  Python : $($pyInfo.Version) ($($pyInfo.Source))" -ForegroundColor Green
Write-Host "  venv   : $(if ($hasVenvMod) { 'OK' } else { 'MISSING (python -m venv unavailable)' })"
Write-Host "  git    : $(if ($gitCmd) { $gitCmd.Source } else { 'NOT FOUND (required for pubmed-mcp)' })"
Write-Host "  uv/uvx : $(if ($uvCmd -and $uvxCmd) { $uvCmd.Source } elseif ($uvCmd) { "$($uvCmd.Source) (uvx missing)" } else { 'NOT FOUND (optional for global CLI & MCP)' })"

$VenvDir = Join-Path $RepoRoot ".venv"
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"

if ($Check) {
    if (Test-Path $VenvPython) {
        $venvVer = Test-PythonSupports310 -Exe $VenvPython
        if (-not $venvVer) {
            Write-Error "Existing .venv at $VenvDir is broken or uses Python < 3.10. Remove .venv and re-run .\install.ps1."
            exit 1
        }
        Write-Host "`nRunning sitaka-research doctor..." -ForegroundColor Cyan
        Invoke-Checked -Exe $VenvPython -ArgList @("-m", "sitaka_research.cli", "doctor") -FailureMessage "sitaka-research doctor failed"
    } else {
        Write-Host "`n[INFO] .venv has not been created yet. Run .\install.ps1 to install." -ForegroundColor Yellow
    }
    exit 0
}

# Step 1: Create venv & install package
Write-Host "`n[Step 1/5] Virtualenv & Package Install..." -ForegroundColor Yellow
if (Test-Path $VenvPython) {
    $venvVer = Test-PythonSupports310 -Exe $VenvPython
    if (-not $venvVer) {
        Write-Error "Existing .venv at $VenvDir is broken or uses Python < 3.10. Remove .venv and re-run .\install.ps1."
        exit 1
    }
} else {
    if (-not $hasVenvMod) {
        Write-Error "Python 'venv' module is unavailable for $($pyInfo.Source)."
        exit 1
    }
    Write-Host "  Creating virtual environment (.venv)..."
    Invoke-Checked -Exe $pyInfo.Cmd -ArgList ($pyInfo.Prefix + @("-m", "venv", $VenvDir)) -FailureMessage "Failed to create .venv"
}

$oldEAP = $ErrorActionPreference
$ErrorActionPreference = "Continue"
& $VenvPython -m pip install --upgrade pip
$pipUpgradeExit = $LASTEXITCODE
$ErrorActionPreference = $oldEAP
if ($pipUpgradeExit -ne 0) {
    Write-Warning "Could not upgrade pip (exit code: $pipUpgradeExit); continuing with existing pip."
}

$installSpec = if ($Dev) { "${RepoRoot}[dev]" } else { "$RepoRoot" }
Write-Host "  Installing package ($installSpec)..."
Invoke-Checked -Exe $VenvPython -ArgList @("-m", "pip", "install", "-e", $installSpec) -FailureMessage "Failed to install sitaka-academic-research-suite package"

# Step 2: Global CLI registration via uv tool install --editable
Write-Host "`n[Step 2/5] Global CLI Registration..." -ForegroundColor Yellow
$VenvCli = Join-Path $VenvDir "Scripts\sitaka-research.exe"
$GlobalCliRegistered = $false

if ($NoGlobal) {
    Write-Host "  Skipped (-NoGlobal). Local CLI is available at: $VenvCli"
} elseif ($Global) {
    if (-not $uvCmd) {
        Write-Error "-Global requires 'uv', but uv was not found on PATH. Install uv from https://docs.astral.sh/uv/."
        exit 1
    }
    Invoke-Checked -Exe "uv" -ArgList @("tool", "install", "--editable", $RepoRoot) -FailureMessage "Global registration via 'uv tool install --editable' failed"
    $GlobalCliRegistered = $true
    Write-Host "  [OK] Global CLI 'sitaka-research' registered." -ForegroundColor Green
} elseif ($uvCmd) {
    if ($SkipWizard) {
        Write-Host "  uv detected. Skipped under -SkipWizard (pass -Global to auto-register, or run):"
        Write-Host "    uv tool install --editable `"$RepoRoot`""
    } else {
        $regChoice = $null
        if (-not [Console]::IsInputRedirected) {
            $regChoice = Read-Host "  uv detected! Register 'sitaka-research' globally via 'uv tool install --editable'? [y/N]"
        } else {
            $regChoice = [Console]::In.ReadLine()
        }
        if ($regChoice -and $regChoice.Trim() -match "^(y|yes)$") {
            $oldEAP = $ErrorActionPreference
            $ErrorActionPreference = "Continue"
            & uv tool install --editable "$RepoRoot"
            $uvExit = $LASTEXITCODE
            $ErrorActionPreference = $oldEAP
            if ($uvExit -eq 0) {
                $GlobalCliRegistered = $true
                Write-Host "  [OK] Global CLI 'sitaka-research' registered." -ForegroundColor Green
            } else {
                Write-Warning "Global registration via uv failed (exit $uvExit). You can still use: $VenvCli"
            }
        } else {
            Write-Host "  Skipped. Local CLI is available at: $VenvCli"
        }
    }
} else {
    Write-Host "  uv is not installed. Local CLI is available at: $VenvCli"
    Write-Host "  (Optional) Install uv from https://docs.astral.sh/uv/ for global CLI & MCP."
}

$globalCmdOnPath = Get-Command sitaka-research -ErrorAction SilentlyContinue
if ($GlobalCliRegistered -and -not $globalCmdOnPath) {
    Write-Host "  [INFO] If 'sitaka-research' is not on PATH in this shell, add %USERPROFILE%\.local\bin (or run 'uv tool update-shell') and restart your terminal." -ForegroundColor Yellow
}

# Step 3: Multi-select platform & stage-and-swap idempotent copy
Write-Host "`n[Step 3/5] Select target platform(s) for skill installation (multiple allowed, e.g., 1,6 or auto or all):" -ForegroundColor Yellow
Write-Host "   1. Antigravity     (~/.gemini/config/skills/sitaka-academic-research-suite)"
Write-Host "   2. Hermes          (~/.hermes/skills/sitaka-academic-research-suite)"
Write-Host "   3. Claude Code     (~/.claude/skills/sitaka-academic-research-suite)"
Write-Host "   4. Codex           (~/.codex/skills/sitaka-academic-research-suite)"
Write-Host "   5. Shared Agents   (~/.agents/skills/sitaka-academic-research-suite)"
Write-Host "   6. Cursor          (~/.cursor/skills/sitaka-academic-research-suite)"
Write-Host "   7. Windsurf        (~/.codeium/windsurf/skills/sitaka-academic-research-suite)"
Write-Host "   8. Gemini CLI      (~/.gemini/skills/sitaka-academic-research-suite)"
Write-Host "   9. OpenCode        (~/.config/opencode/skills/sitaka-academic-research-suite)"
Write-Host "  10. GitHub Copilot  (~/.copilot/skills/sitaka-academic-research-suite)"
Write-Host "  11. All platforms above (all)"
Write-Host "   0. Standalone CLI only (cli)"
Write-Host "  auto: Auto-detect installed agents + Shared Agents (default)"

$platformMap = [ordered]@{
    "antigravity" = (Join-Path $HOME ".gemini\config\skills\sitaka-academic-research-suite")
    "hermes"      = (Join-Path $HOME ".hermes\skills\sitaka-academic-research-suite")
    "claude"      = (Join-Path $HOME ".claude\skills\sitaka-academic-research-suite")
    "codex"       = (Join-Path $HOME ".codex\skills\sitaka-academic-research-suite")
    "shared"      = (Join-Path $HOME ".agents\skills\sitaka-academic-research-suite")
    "cursor"      = (Join-Path $HOME ".cursor\skills\sitaka-academic-research-suite")
    "windsurf"    = (Join-Path $HOME ".codeium\windsurf\skills\sitaka-academic-research-suite")
    "gemini"      = (Join-Path $HOME ".gemini\skills\sitaka-academic-research-suite")
    "opencode"    = (Join-Path $HOME ".config\opencode\skills\sitaka-academic-research-suite")
    "copilot"     = (Join-Path $HOME ".copilot\skills\sitaka-academic-research-suite")
}

$detectedKeys = Get-DetectedPlatforms
Write-Host "  Detected agents: $($detectedKeys -join ', ')" -ForegroundColor DarkCyan

$platformParsed = $null
if ($PSBoundParameters.ContainsKey("Platform")) {
    $choiceInput = ($Platform -join ",")
    $platformParsed = Resolve-PlatformSelection -RawChoice $choiceInput -PlatformMap $platformMap -DetectedKeys $detectedKeys
    if (-not $platformParsed.Ok) {
        Write-Error $platformParsed.Error
        exit 1
    }
} else {
    while ($true) {
        $rawChoice = $null
        if (-not [Console]::IsInputRedirected) {
            $rawChoice = Read-Host "Your choice [0-11, auto, all, comma-separated] (default: auto)"
        } else {
            $rawChoice = [Console]::In.ReadLine()
        }
        if ($null -eq $rawChoice -or [string]::IsNullOrWhiteSpace($rawChoice)) {
            $rawChoice = "auto"
        }
        $platformParsed = Resolve-PlatformSelection -RawChoice $rawChoice -PlatformMap $platformMap -DetectedKeys $detectedKeys
        if ($platformParsed.Ok) {
            break
        }
        Write-Warning $platformParsed.Error
    }
}

$selectedKeys = $platformParsed.SelectedKeys
$standaloneOnly = $platformParsed.StandaloneOnly

if ($standaloneOnly) {
    Write-Host "  Standalone CLI mode selected (skill directories will not be copied)." -ForegroundColor Cyan
}

$assetDirs = @("skills", "gsd", "mcp", "docs")
$legacyAssetDirs = @("workflows", "agents")
$topLevelSkills = @(
    "sitaka",
    "sitaka-research",
    "sitaka-cite",
    "sitaka-doi",
    "sitaka-gap",
    "sitaka-write",
    "sitaka-polish",
    "sitaka-publish",
    "sitaka-export",
    "sitaka-audit",
    "sitaka-extract"
)
$skillManifestSrc = Join-Path $RepoRoot "SKILL.md"
foreach ($key in $selectedKeys) {
    $dest = $platformMap[$key]
    New-Item -ItemType Directory -Force -Path $dest | Out-Null
    $stageDir = Join-Path $dest ".sitaka-stage-$PID"
    if (Test-Path $stageDir) {
        Remove-Item -Recurse -Force $stageDir
    }
    New-Item -ItemType Directory -Force -Path $stageDir | Out-Null
    try {
        Copy-Item $skillManifestSrc (Join-Path $stageDir "SKILL.md") -Force
        foreach ($sub in $assetDirs) {
            $srcSub = Join-Path $RepoRoot $sub
            if (Test-Path $srcSub) {
                Copy-Item $srcSub (Join-Path $stageDir $sub) -Recurse -Force
            }
        }
        Move-Item (Join-Path $stageDir "SKILL.md") (Join-Path $dest "SKILL.md") -Force
        foreach ($sub in $assetDirs) {
            $dstSub = Join-Path $dest $sub
            $stagedSub = Join-Path $stageDir $sub
            if (Test-Path $dstSub) {
                Remove-Item -Recurse -Force $dstSub
            }
            if (Test-Path $stagedSub) {
                Move-Item $stagedSub $dstSub
            }
        }
        foreach ($legacySub in $legacyAssetDirs) {
            $dstLegacy = Join-Path $dest $legacySub
            if (Test-Path $dstLegacy) {
                Remove-Item -Recurse -Force $dstLegacy
            }
        }
    } finally {
        if (Test-Path $stageDir) {
            Remove-Item -Recurse -Force $stageDir -ErrorAction SilentlyContinue
        }
    }
    Write-Host "  [OK] Installed to ($key): $dest" -ForegroundColor Green

    $skillsRoot = Split-Path -Parent $dest
    foreach ($cmdSkill in $topLevelSkills) {
        $srcCmdDir = Join-Path $RepoRoot "skills\$cmdSkill"
        if (-not (Test-Path (Join-Path $srcCmdDir "SKILL.md") -PathType Leaf)) {
            continue
        }
        $dstCmdDir = Join-Path $skillsRoot $cmdSkill
        $cmdStage = Join-Path $skillsRoot ".sitaka-cmd-stage-$cmdSkill-$PID"
        if (Test-Path $cmdStage) {
            Remove-Item -Recurse -Force $cmdStage
        }
        try {
            Copy-Item $srcCmdDir $cmdStage -Recurse -Force
            if (Test-Path $dstCmdDir) {
                Remove-Item -Recurse -Force $dstCmdDir
            }
            Move-Item $cmdStage $dstCmdDir
        } finally {
            if (Test-Path $cmdStage) {
                Remove-Item -Recurse -Force $cmdStage -ErrorAction SilentlyContinue
            }
        }
    }
    Write-Host "  [OK] Synced $($topLevelSkills.Count) top-level Sitaka command skills to ($key): $skillsRoot" -ForegroundColor Green
}

# Step 4: Sync .env & launch 4-stage Setup Wizard
Write-Host "`n[Step 4/5] Sync .env & Setup Wizard..." -ForegroundColor Yellow
$EnvFile = Join-Path $RepoRoot ".env"
$EnvExample = Join-Path $RepoRoot ".env.example"
$WizardScript = Join-Path $RepoRoot "scripts\setup_wizard.py"

if (Test-Path $EnvExample -PathType Leaf) {
    Invoke-Checked -Exe $VenvPython -ArgList @($WizardScript, "--sync-env", "--env", $EnvFile) -FailureMessage "Failed to sync .env from .env.example"
} elseif (-not (Test-Path $EnvFile)) {
    New-Item -ItemType File -Path $EnvFile -Force | Out-Null
    Write-Warning ".env.example not found; created empty .env."
}

$runnableCli = if ($globalCmdOnPath) { "sitaka-research" } else { $VenvCli }
$mcpHosts = @($selectedKeys | Where-Object { $_ -in @("antigravity", "hermes", "claude", "codex", "cursor", "windsurf", "gemini", "opencode", "copilot") })
if (-not $SkipWizard) {
    $wizardArgs = @($WizardScript, "--env", $EnvFile)
    if ($Reconfigure) {
        $wizardArgs += "--reconfigure"
    }
    if ($mcpHosts.Count -gt 0) {
        $wizardArgs += "--platforms"
        $wizardArgs += $mcpHosts
    }
    Write-Host "  Launching 4-Stage Setup Wizard..." -ForegroundColor Cyan
    Invoke-Checked -Exe $VenvPython -ArgList $wizardArgs -FailureMessage "Setup wizard failed"
} else {
    Write-Host "  Setup wizard skipped (-SkipWizard). Run later via: $runnableCli setup" -ForegroundColor Cyan
}

# Step 5: Auto-Doctor & Final Summary
Write-Host "`n[Step 5/5] Final Verification (sitaka-research doctor)..." -ForegroundColor Yellow
Invoke-Checked -Exe $VenvPython -ArgList @("-m", "sitaka_research.cli", "doctor") -FailureMessage "sitaka-research doctor verification failed"

Write-Host "`n==================================================================" -ForegroundColor Green
Write-Host "  Installation complete!" -ForegroundColor Green
Write-Host "  Local CLI : $VenvCli" -ForegroundColor Green
if ($GlobalCliRegistered -or $globalCmdOnPath) {
    Write-Host "  Global CLI: sitaka-research" -ForegroundColor Green
}
if ($selectedKeys.Count -gt 0 -or (-not $SkipWizard)) {
    Write-Host "  Note      : If you installed skills/MCP servers, restart your AI agent/IDE to reload them." -ForegroundColor Yellow
}
Write-Host "==================================================================" -ForegroundColor Green
