"""Tests for install.ps1, install.sh, and setup_wizard.py --sync-env."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest
from scripts import setup_wizard

REPO_ROOT = Path(__file__).resolve().parents[1]
INSTALL_PS1 = REPO_ROOT / "install.ps1"
INSTALL_SH = REPO_ROOT / "install.sh"


def _find_powershell() -> str | None:
    for candidate in ("pwsh", "powershell"):
        found = shutil.which(candidate)
        if found:
            return found
    return None


def _find_usable_bash() -> str | None:
    if os.name == "nt":
        git_bash = Path(r"C:\Program Files\Git\bin\bash.exe")
        if git_bash.is_file():
            return str(git_bash)
        return None
    return shutil.which("bash")


def test_setup_wizard_sync_env_cli_creates_and_merges(tmp_path: Path, monkeypatch) -> None:
    example = tmp_path / ".env.example"
    example.write_text(
        "CROSSREF_EMAIL=your_email@example.com\nNEW_VAR=default_val\n",
        encoding="utf-8",
    )
    env_file = tmp_path / ".env"
    env_file.write_text("CROSSREF_EMAIL=researcher@univ.edu\n", encoding="utf-8")

    monkeypatch.setattr(setup_wizard, "REPO_ROOT", tmp_path)
    rc = setup_wizard.main(["--sync-env", "--env", str(env_file)])
    assert rc == 0

    content = env_file.read_text(encoding="utf-8")
    assert "CROSSREF_EMAIL=researcher@univ.edu" in content
    assert "NEW_VAR=default_val" in content


def test_install_sh_line_endings_and_parity_contracts() -> None:
    raw_bytes = INSTALL_SH.read_bytes()
    assert b"\r" not in raw_bytes, "install.sh must use LF line endings only"

    text = raw_bytes.decode("utf-8")
    assert text.startswith("#!/usr/bin/env bash\nset -euo pipefail\n")
    for required_flag in (
        "--dev",
        "--skip-wizard",
        "--reconfigure",
        "--global",
        "--no-global",
        "--platform",
        "--check",
        "--help",
        "--sync-env",
        "claude-code",
        "cursor",
        "windsurf",
        "gemini-cli",
        "opencode",
        "github-copilot",
        "detect_installed_platforms",
        ".sitaka-stage-",
    ):
        assert required_flag in text

    # Ensure no bare `read -rp` outside an `if read -rp` guard under set -euo pipefail
    for line in text.splitlines():
        stripped = line.strip()
        if "read -rp " in stripped:
            assert stripped.startswith("if read -rp "), f"Unguarded read -rp found: {stripped}"


def test_install_ps1_ast_and_cli_flags() -> None:
    ps = _find_powershell()
    if ps is None:
        pytest.skip("PowerShell not available")

    ps_script = f"""
$err = $null
[void][System.Management.Automation.Language.Parser]::ParseFile('{INSTALL_PS1}', [ref]$null, [ref]$err)
if ($err.Count -ne 0) {{
    $err | ForEach-Object {{ Write-Error $_.Message }}
    exit 1
}}
"""
    res = subprocess.run([ps, "-NoProfile", "-Command", ps_script], capture_output=True, text=True, check=False)
    assert res.returncode == 0, res.stderr

    help_res = subprocess.run(
        [ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(INSTALL_PS1), "-Help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert help_res.returncode == 0
    assert "-Global" in help_res.stdout
    assert "-Reconfigure" in help_res.stdout

    conflict_res = subprocess.run(
        [ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(INSTALL_PS1), "-Global", "-NoGlobal"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert conflict_res.returncode != 0

    check_res = subprocess.run(
        [ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(INSTALL_PS1), "-Check"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert check_res.returncode == 0
    assert "Preflight Check" in check_res.stdout


def test_install_ps1_platform_resolution_cases() -> None:
    ps = _find_powershell()
    if ps is None:
        pytest.skip("PowerShell not available")

    harness = f"""
$tokens = $null
$errors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile('{INSTALL_PS1}', [ref]$tokens, [ref]$errors)
if ($errors.Count -ne 0) {{ exit 1 }}
$fn = $ast.FindAll({{ param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq 'Resolve-PlatformSelection' }}, $true) | Select-Object -First 1
if (-not $fn) {{ Write-Error 'Missing Resolve-PlatformSelection'; exit 2 }}
Invoke-Expression $fn.Extent.Text
$map = [ordered]@{{
    antigravity='a'; hermes='b'; claude='c'; codex='d'; shared='e';
    cursor='f'; windsurf='g'; gemini='h'; opencode='i'; copilot='j'
}}

$r1 = Resolve-PlatformSelection -RawChoice '1,claude-code,cursor,gemini-cli,github-copilot' -PlatformMap $map
if (-not $r1.Ok -or ($r1.SelectedKeys -join ',') -ne 'antigravity,claude,cursor,gemini,copilot') {{ exit 11 }}

$r2 = Resolve-PlatformSelection -RawChoice 'invalid_plat' -PlatformMap $map
if ($r2.Ok) {{ exit 12 }}

$r3 = Resolve-PlatformSelection -RawChoice '1,0' -PlatformMap $map
if ($r3.Ok) {{ exit 13 }}

$r4 = Resolve-PlatformSelection -RawChoice 'cli' -PlatformMap $map
if (-not $r4.Ok -or -not $r4.StandaloneOnly -or $r4.SelectedKeys.Count -ne 0) {{ exit 14 }}

$r5 = Resolve-PlatformSelection -RawChoice '   ' -PlatformMap $map
if ($r5.Ok) {{ exit 15 }}

$r6 = Resolve-PlatformSelection -RawChoice 'auto' -PlatformMap $map -DetectedKeys @('cursor','shared')
if (-not $r6.Ok -or ($r6.SelectedKeys -join ',') -ne 'cursor,shared') {{ exit 16 }}

$r7 = Resolve-PlatformSelection -RawChoice '11' -PlatformMap $map
if (-not $r7.Ok -or $r7.SelectedKeys.Count -ne 10) {{ exit 17 }}
"""
    res = subprocess.run([ps, "-NoProfile", "-Command", harness], capture_output=True, text=True, check=False)
    assert res.returncode == 0, f"exit={res.returncode} stderr={res.stderr}"


def test_install_sh_syntax_and_cli_flags_when_bash_available() -> None:
    bash = _find_usable_bash()
    if bash is None:
        pytest.skip("Usable bash binary not available")

    syntax = subprocess.run([bash, "-n", str(INSTALL_SH)], capture_output=True, text=True, check=False)
    assert syntax.returncode == 0, syntax.stderr

    help_res = subprocess.run([bash, str(INSTALL_SH), "--help"], capture_output=True, text=True, check=False)
    assert help_res.returncode == 0
    assert "--global" in help_res.stdout
    assert "--reconfigure" in help_res.stdout

    conflict_res = subprocess.run(
        [bash, str(INSTALL_SH), "--global", "--no-global"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert conflict_res.returncode != 0


def test_installers_bundle_gsd_and_clean_legacy_dirs() -> None:
    ps1_text = INSTALL_PS1.read_text(encoding="utf-8")
    assert '$assetDirs = @("skills", "gsd", "mcp", "docs")' in ps1_text
    assert '$legacyAssetDirs = @("workflows", "agents")' in ps1_text

    sh_text = INSTALL_SH.read_text(encoding="utf-8")
    assert "for sub in skills gsd mcp docs; do" in sh_text
    assert "for legacy_sub in workflows agents; do" in sh_text


def test_gitattributes_enforces_installer_line_endings() -> None:
    gitattributes = REPO_ROOT / ".gitattributes"
    assert gitattributes.is_file()

    raw_bytes = gitattributes.read_bytes()
    assert b"\r" not in raw_bytes, ".gitattributes must use LF line endings only"
    assert not raw_bytes.startswith(b"\xef\xbb\xbf"), ".gitattributes must not have a UTF-8 BOM"

    text = raw_bytes.decode("utf-8")
    for required_rule in (
        "* text=auto eol=lf",
        "*.sh text eol=lf",
        "*.ps1 text eol=crlf",
        "src/sitaka_research/ui/setup_wizard.html",
        "uv.lock",
    ):
        assert required_rule in text

    git = shutil.which("git")
    if git is not None and (REPO_ROOT / ".git").exists():
        res = subprocess.run(
            [git, "-C", str(REPO_ROOT), "check-attr", "eol", "--", "install.sh", "install.ps1", "pyproject.toml"],
            capture_output=True,
            text=True,
            check=False,
        )
        assert res.returncode == 0, res.stderr
        attrs = {}
        for line in res.stdout.splitlines():
            parts = line.split(": ")
            if len(parts) == 3:
                attrs[parts[0]] = f"{parts[1]}: {parts[2]}"
        assert attrs.get("install.sh") == "eol: lf", res.stdout
        assert attrs.get("install.ps1") == "eol: crlf", res.stdout
        assert attrs.get("pyproject.toml") == "eol: lf", res.stdout
