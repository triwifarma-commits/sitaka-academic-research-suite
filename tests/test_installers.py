"""Tests for uv-first distribution hygiene, setup_cli --sync-env, and .gitattributes."""

from __future__ import annotations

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
PYPROJECT_PATH = REPO_ROOT / "pyproject.toml"


def _expected_release_tag() -> str:
    version = tomllib.loads(PYPROJECT_PATH.read_text(encoding="utf-8"))["project"]["version"]
    return f"v{version}"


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


def test_no_root_installer_scripts_or_remote_script_bootstrap() -> None:
    assert not (REPO_ROOT / "install.ps1").exists(), "install.ps1 should not be tracked in repository root"
    assert not (REPO_ROOT / "install.sh").exists(), "install.sh should not be tracked in repository root"

    expected_tag = _expected_release_tag()
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert f"archive/refs/tags/{expected_tag}.zip" in readme
    assert "uv tool install" in readme
    assert "sitaka-research setup" in readme
    assert "astral.sh/uv/install" not in readme
    assert "Invoke-Expression" not in readme
    assert "ExecutionPolicy" not in readme

    setup_cli_src = (REPO_ROOT / "src" / "sitaka_research" / "setup_cli.py").read_text(encoding="utf-8")
    assert "astral.sh/uv/install" not in setup_cli_src
    assert "ExecutionPolicy" not in setup_cli_src


def test_gitattributes_enforces_line_endings() -> None:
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
            [
                git,
                "-C",
                str(REPO_ROOT),
                "check-attr",
                "eol",
                "--",
                "pyproject.toml",
                "src/sitaka_research/ui/setup_wizard.html",
            ],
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
        assert attrs.get("pyproject.toml") == "eol: lf", res.stdout
        assert attrs.get("src/sitaka_research/ui/setup_wizard.html") == "eol: lf", res.stdout
