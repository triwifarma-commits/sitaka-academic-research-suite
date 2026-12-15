"""Tests for thin 1-line installers (install.ps1, install.sh), setup_cli --sync-env, and .gitattributes."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python 3.10 fallback
    from pip._vendor import tomli as tomllib  # type: ignore[no-redef]

import pytest

from sitaka_research import setup_cli as setup_wizard

REPO_ROOT = Path(__file__).resolve().parents[1]
INSTALL_PS1 = REPO_ROOT / "install.ps1"
INSTALL_SH = REPO_ROOT / "install.sh"
PYPROJECT_PATH = REPO_ROOT / "pyproject.toml"


def _expected_release_tag() -> str:
    version = tomllib.loads(PYPROJECT_PATH.read_text(encoding="utf-8"))["project"]["version"]
    return f"v{version}"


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
    return shutil.which("sh") or shutil.which("bash")


def test_setup_wizard_sync_env_cli_creates_and_merges(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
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


def test_install_sh_line_endings_and_contracts() -> None:
    raw_bytes = INSTALL_SH.read_bytes()
    assert b"\r" not in raw_bytes, "install.sh must use LF line endings only"

    text = raw_bytes.decode("utf-8")
    expected_tag = _expected_release_tag()
    assert text.startswith("#!/usr/bin/env sh\nset -eu\n")
    assert f'DEFAULT_REF="{expected_tag}"' in text
    assert "archive/refs/heads/main.zip" not in text, "install.sh must not default to floating main.zip"
    for required in (
        "--cli",
        "--no-wizard",
        "--ref",
        "--sha256",
        "--help",
        "uv tool install",
        "sitaka-research setup",
        "archive/refs/tags/${EFFECTIVE_REF}.zip",
        "archive/refs/heads/${EFFECTIVE_REF}.zip",
        "archive/${EFFECTIVE_REF}.zip",
        "sha256sum",
        "shasum -a 256",
        'rm -rf "$TMP_DIR"',
    ):
        assert required in text


def test_install_ps1_ast_and_cli_flags() -> None:
    raw_bytes = INSTALL_PS1.read_bytes()
    assert b"\r\n" in raw_bytes, "install.ps1 must use CRLF line endings"
    assert b"\n" not in raw_bytes.replace(b"\r\n", b""), "install.ps1 must not contain bare LF line endings"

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

    expected_tag = _expected_release_tag()
    help_res = subprocess.run(
        [ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(INSTALL_PS1), "-Help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert help_res.returncode == 0
    assert "-Cli" in help_res.stdout
    assert "-NoWizard" in help_res.stdout
    assert "-Ref" in help_res.stdout
    assert "-Sha256" in help_res.stdout
    assert expected_tag in help_res.stdout

    bad_ref = subprocess.run(
        [ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(INSTALL_PS1), "-Ref", "../evil"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad_ref.returncode != 0

    bad_sha = subprocess.run(
        [ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(INSTALL_PS1), "-Sha256", "not-a-valid-sha256"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad_sha.returncode != 0

    ps1_text = INSTALL_PS1.read_text(encoding="utf-8")
    assert f'$DefaultRef = "{expected_tag}"' in ps1_text
    assert "archive/refs/heads/main.zip" not in ps1_text, "install.ps1 must not default to floating main.zip"
    for required in (
        "uv tool install",
        "sitaka-research",
        "archive/refs/tags/$EffectiveRef.zip",
        "archive/refs/heads/$EffectiveRef.zip",
        "archive/$EffectiveRef.zip",
        "Get-FileHash",
        "-Algorithm SHA256",
        "Remove-Item -Force $TempArchive",
    ):
        assert required in ps1_text


def test_install_sh_syntax_and_cli_flags_when_sh_available() -> None:
    sh_bin = _find_usable_bash()
    if sh_bin is None:
        pytest.skip("Usable sh/bash binary not available")

    syntax = subprocess.run([sh_bin, "-n", str(INSTALL_SH)], capture_output=True, text=True, check=False)
    assert syntax.returncode == 0, syntax.stderr

    expected_tag = _expected_release_tag()
    help_res = subprocess.run([sh_bin, str(INSTALL_SH), "--help"], capture_output=True, text=True, check=False)
    assert help_res.returncode == 0
    assert "--cli" in help_res.stdout
    assert "--no-wizard" in help_res.stdout
    assert "--ref" in help_res.stdout
    assert "--sha256" in help_res.stdout
    assert expected_tag in help_res.stdout

    bad_ref = subprocess.run([sh_bin, str(INSTALL_SH), "--ref", "../evil"], capture_output=True, text=True, check=False)
    assert bad_ref.returncode != 0

    bad_sha = subprocess.run(
        [sh_bin, str(INSTALL_SH), "--sha256", "not-a-valid-sha256"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad_sha.returncode != 0

    bad_res = subprocess.run([sh_bin, str(INSTALL_SH), "--unknown-flag"], capture_output=True, text=True, check=False)
    assert bad_res.returncode != 0

    assert re.search(r'DEFAULT_REF="v\d+\.\d+\.\d+"', INSTALL_SH.read_text(encoding="utf-8"))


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
