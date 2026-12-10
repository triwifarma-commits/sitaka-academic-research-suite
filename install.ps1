<#
.SYNOPSIS
    Audited 6-step multi-platform Windows installer for Sitaka Academic Research Suite.
.DESCRIPTION
    Step 0: Preflight check (Python >= 3.10, git, uv/uvx, flags)
    Step 1: Virtualenv (.venv) & editable package install (optional -Dev)
    Step 2: Optional global CLI registration via 'uv tool install --editable'
    Step 3: Idempotent multi-platform skill copy (prevents nested directories)
    Step 4: Sync .env & launch 4-stage setup_wizard.py (unless -SkipWizard)
    Step 5: Auto-doctor verification & final summary
#>
[CmdletBinding()]
param(
    [switch]$Dev,
    [switch]$SkipWizard,
    [string[]]$Platform = @(),
    [switch]$Check
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path

function Invoke-Checked {
    param(
        [Parameter(Mandatory = $true)][string]$Exe,
        [string[]]$ArgList = @(),
        [string]$FailureMessage = "Perintah gagal dijalankan"
    )
    & $Exe @ArgList
    if ($LASTEXITCODE -ne 0) {
        Write-Error "$FailureMessage (exit code: $LASTEXITCODE)"
        exit $LASTEXITCODE
    }
}

function Resolve-Python310 {
    $candidates = @(
        @{ Cmd = "python"; Prefix = @() },
        @{ Cmd = "py"; Prefix = @("-3") }
    )
    foreach ($cand in $candidates) {
        $found = Get-Command $cand.Cmd -ErrorAction SilentlyContinue
        if (-not $found) { continue }
        $oldEAP = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        try {
            $verOut = & $cand.Cmd @($cand.Prefix + @("-c", "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}'); raise SystemExit(0 if sys.version_info >= (3, 10) else 1)")) 2>$null
            $code = $LASTEXITCODE
        } finally {
            $ErrorActionPreference = $oldEAP
        }
        if ($code -eq 0 -and $verOut) {
            $verStr = ($verOut | Select-Object -Last 1).ToString().Trim()
            return @{ Cmd = $cand.Cmd; Prefix = $cand.Prefix; Version = $verStr; Source = $found.Source }
        }
    }
    return $null
}

Write-Host "==================================================================" -ForegroundColor Cyan
Write-Host "  SITAKA ACADEMIC RESEARCH SUITE - 6-STEP INSTALLER (Windows)" -ForegroundColor Cyan
Write-Host "==================================================================" -ForegroundColor Cyan

# Step 0: Preflight Check
Write-Host "`n[Step 0/5] Preflight Check..." -ForegroundColor Yellow
$pyInfo = Resolve-Python310
if (-not $pyInfo) {
    Write-Error "Python 3.10+ tidak ditemukan (atau hanya stub Microsoft Store). Install Python 3.10+ dari https://www.python.org/downloads/ dan centang 'Add Python to PATH'."
    exit 1
}
$gitCmd = Get-Command git -ErrorAction SilentlyContinue
$uvCmd = Get-Command uv -ErrorAction SilentlyContinue
$uvxCmd = Get-Command uvx -ErrorAction SilentlyContinue

Write-Host "  Python : $($pyInfo.Version) ($($pyInfo.Source))" -ForegroundColor Green
Write-Host "  git    : $(if ($gitCmd) { $gitCmd.Source } else { 'TIDAK DITEMUKAN (diperlukan untuk pubmed-mcp)' })"
Write-Host "  uv/uvx : $(if ($uvCmd -and $uvxCmd) { $uvCmd.Source } else { 'TIDAK DITEMUKAN (opsional untuk global CLI & MCP)' })"

$VenvDir = Join-Path $RepoRoot ".venv"
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"

if ($Check) {
    if (Test-Path $VenvPython) {
        Write-Host "`nMenjalankan sitaka-research doctor..." -ForegroundColor Cyan
        Invoke-Checked -Exe $VenvPython -ArgList @("-m", "sitaka_research.cli", "doctor") -FailureMessage "sitaka-research doctor gagal"
    } else {
        Write-Host "`n[INFO] .venv belum dibuat. Jalankan .\install.ps1 untuk instalasi." -ForegroundColor Yellow
    }
    exit 0
}

# Step 1: Create venv & install package
Write-Host "`n[Step 1/5] Virtualenv & Package Install..." -ForegroundColor Yellow
if (-not (Test-Path $VenvPython)) {
    Write-Host "  Membuat virtual environment (.venv)..."
    Invoke-Checked -Exe $pyInfo.Cmd -ArgList ($pyInfo.Prefix + @("-m", "venv", $VenvDir)) -FailureMessage "Gagal membuat .venv"
}
Invoke-Checked -Exe $VenvPython -ArgList @("-m", "pip", "install", "--upgrade", "pip") -FailureMessage "Gagal upgrade pip"
$installSpec = if ($Dev) { "${RepoRoot}[dev]" } else { "$RepoRoot" }
Write-Host "  Menginstal paket ($installSpec)..."
Invoke-Checked -Exe $VenvPython -ArgList @("-m", "pip", "install", "-e", $installSpec) -FailureMessage "Gagal menginstal paket sitaka-academic-research-suite"

# Step 2: Global CLI registration via uv tool install --editable
Write-Host "`n[Step 2/5] Registrasi Global CLI..." -ForegroundColor Yellow
$VenvCli = Join-Path $VenvDir "Scripts\sitaka-research.exe"
if ($uvCmd) {
    if ($SkipWizard) {
        Write-Host "  uv terdeteksi. Dilewati saat -SkipWizard; untuk global CLI jalankan:"
        Write-Host "    uv tool install --editable `"$RepoRoot`""
    } else {
        $regChoice = Read-Host "  uv terdeteksi! Daftarkan 'sitaka-research' secara global via 'uv tool install --editable'? [y/N]"
        if ($regChoice -match "^(y|yes)$") {
            $oldEAP = $ErrorActionPreference
            $ErrorActionPreference = "Continue"
            & uv tool install --editable "$RepoRoot"
            $uvExit = $LASTEXITCODE
            $ErrorActionPreference = $oldEAP
            if ($uvExit -eq 0) {
                Write-Host "  [OK] CLI 'sitaka-research' terdaftar secara global." -ForegroundColor Green
            } else {
                Write-Warning "Registrasi global via uv gagal (exit $uvExit). Anda tetap bisa memakai: $VenvCli"
            }
        } else {
            Write-Host "  Dilewati. CLI lokal tersedia di: $VenvCli"
        }
    }
} else {
    Write-Host "  uv belum terpasang. CLI lokal tersedia di: $VenvCli"
    Write-Host "  (Opsional) Install uv dari https://docs.astral.sh/uv/ untuk global CLI & MCP."
}

# Step 3: Multi-select platform & idempotent copy
Write-Host "`n[Step 3/5] Pilih platform tujuan instalasi skill (bisa lebih dari satu, mis. 1,2 atau all):" -ForegroundColor Yellow
Write-Host "  1. Antigravity   (~/.gemini/config/skills/sitaka-academic-research-suite)"
Write-Host "  2. Hermes        (~/.hermes/skills/sitaka-academic-research-suite)"
Write-Host "  3. Claude Code   (~/.claude/skills/sitaka-academic-research-suite)"
Write-Host "  4. Codex         (~/.codex/skills/sitaka-academic-research-suite)"
Write-Host "  5. Shared Agents (~/.agents/skills/sitaka-academic-research-suite)"
Write-Host "  6. Semua platform di atas (all)"
Write-Host "  7. CLI standalone saja (tanpa salin ke folder agent)"

if ($Platform.Count -eq 0 -or [string]::IsNullOrWhiteSpace(($Platform -join ""))) {
    $choiceInput = Read-Host "Pilihan Anda [1-7, pisahkan koma] (default: 6)"
    if ([string]::IsNullOrWhiteSpace($choiceInput)) { $choiceInput = "6" }
} else {
    $choiceInput = ($Platform -join ",")
}

$tokens = $choiceInput.ToLower().Split(@(",", " "), [System.StringSplitOptions]::RemoveEmptyEntries)
$platformMap = [ordered]@{
    "antigravity" = (Join-Path $HOME ".gemini\config\skills\sitaka-academic-research-suite")
    "hermes"      = (Join-Path $HOME ".hermes\skills\sitaka-academic-research-suite")
    "claude"      = (Join-Path $HOME ".claude\skills\sitaka-academic-research-suite")
    "codex"       = (Join-Path $HOME ".codex\skills\sitaka-academic-research-suite")
    "shared"      = (Join-Path $HOME ".agents\skills\sitaka-academic-research-suite")
}

$selectedKeys = New-Object System.Collections.Generic.List[string]
$standaloneOnly = $false

foreach ($tok in $tokens) {
    switch ($tok) {
        "1" { if (-not $selectedKeys.Contains("antigravity")) { $selectedKeys.Add("antigravity") } }
        "antigravity" { if (-not $selectedKeys.Contains("antigravity")) { $selectedKeys.Add("antigravity") } }
        "2" { if (-not $selectedKeys.Contains("hermes")) { $selectedKeys.Add("hermes") } }
        "hermes" { if (-not $selectedKeys.Contains("hermes")) { $selectedKeys.Add("hermes") } }
        "3" { if (-not $selectedKeys.Contains("claude")) { $selectedKeys.Add("claude") } }
        "claude" { if (-not $selectedKeys.Contains("claude")) { $selectedKeys.Add("claude") } }
        "4" { if (-not $selectedKeys.Contains("codex")) { $selectedKeys.Add("codex") } }
        "codex" { if (-not $selectedKeys.Contains("codex")) { $selectedKeys.Add("codex") } }
        "5" { if (-not $selectedKeys.Contains("shared")) { $selectedKeys.Add("shared") } }
        "shared" { if (-not $selectedKeys.Contains("shared")) { $selectedKeys.Add("shared") } }
        "6" {
            foreach ($k in $platformMap.Keys) {
                if (-not $selectedKeys.Contains($k)) { $selectedKeys.Add($k) }
            }
        }
        "all" {
            foreach ($k in $platformMap.Keys) {
                if (-not $selectedKeys.Contains($k)) { $selectedKeys.Add($k) }
            }
        }
        "7" { $standaloneOnly = $true }
        "cli" { $standaloneOnly = $true }
        default {
            Write-Warning "Pilihan platform tidak dikenal: '$tok' (diabaikan)"
        }
    }
}

if ($standaloneOnly -and $selectedKeys.Count -eq 0) {
    Write-Host "  Mode CLI standalone dipilih (tidak menyalin folder skill)." -ForegroundColor Cyan
} elseif ($selectedKeys.Count -eq 0) {
    Write-Host "  Tidak ada platform skill valid dipilih; melanjutkan dengan mode CLI standalone." -ForegroundColor Yellow
}

$assetDirs = @("workflows", "skills", "agents", "mcp", "docs")
foreach ($key in $selectedKeys) {
    $dest = $platformMap[$key]
    New-Item -ItemType Directory -Force -Path $dest | Out-Null
    Copy-Item (Join-Path $RepoRoot "SKILL.md") (Join-Path $dest "SKILL.md") -Force
    foreach ($sub in $assetDirs) {
        $srcSub = Join-Path $RepoRoot $sub
        $dstSub = Join-Path $dest $sub
        if (Test-Path $dstSub) {
            Remove-Item -Recurse -Force $dstSub
        }
        if (Test-Path $srcSub) {
            Copy-Item $srcSub $dstSub -Recurse -Force
        }
    }
    Write-Host "  [OK] Terpasang ke ($key): $dest" -ForegroundColor Green
}

# Step 4: Sync .env & launch 4-stage Setup Wizard
Write-Host "`n[Step 4/5] Sinkronisasi .env & Setup Wizard..." -ForegroundColor Yellow
$EnvFile = Join-Path $RepoRoot ".env"
if (-not (Test-Path $EnvFile)) {
    Copy-Item (Join-Path $RepoRoot ".env.example") $EnvFile
    Write-Host "  File .env dibuat dari .env.example." -ForegroundColor Green
}

$mcpHosts = @($selectedKeys | Where-Object { $_ -in @("antigravity", "hermes", "claude", "codex") })
if (-not $SkipWizard) {
    $wizardArgs = @((Join-Path $RepoRoot "scripts\setup_wizard.py"))
    if ($mcpHosts.Count -gt 0) {
        $wizardArgs += "--platforms"
        $wizardArgs += $mcpHosts
    }
    Write-Host "  Menjalankan 4-Stage Setup Wizard..." -ForegroundColor Cyan
    Invoke-Checked -Exe $VenvPython -ArgList $wizardArgs -FailureMessage "Setup wizard gagal"
} else {
    Write-Host "  Setup wizard dilewati (-SkipWizard). Jalankan nanti via: sitaka-research setup" -ForegroundColor Cyan
}

# Step 5: Auto-Doctor & Final Summary
Write-Host "`n[Step 5/5] Verifikasi Akhir (sitaka-research doctor)..." -ForegroundColor Yellow
Invoke-Checked -Exe $VenvPython -ArgList @("-m", "sitaka_research.cli", "doctor") -FailureMessage "Verifikasi sitaka-research doctor gagal"

Write-Host "`n==================================================================" -ForegroundColor Green
Write-Host "  Instalasi selesai!" -ForegroundColor Green
Write-Host "  CLI lokal : $VenvCli" -ForegroundColor Green
if ($selectedKeys.Count -gt 0 -or (-not $SkipWizard)) {
    Write-Host "  Catatan   : Jika Anda baru memasang skill/MCP, restart AI agent/IDE Anda agar konfigurasi termuat." -ForegroundColor Yellow
}
Write-Host "==================================================================" -ForegroundColor Green
