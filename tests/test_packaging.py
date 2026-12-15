"""Packaging, metadata, and zero-Pydantic/zero-Rust guard tests."""

from __future__ import annotations

import ast
import importlib.metadata as importlib_metadata
import re
from pathlib import Path
from typing import Any

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python 3.10 fallback
    from pip._vendor import tomli as tomllib  # type: ignore[no-redef]

import pytest

import sitaka_research

REPO_ROOT = Path(__file__).resolve().parents[1]
PYPROJECT_PATH = REPO_ROOT / "pyproject.toml"
REQUIREMENTS_PATH = REPO_ROOT / "requirements.txt"
MANIFEST_PATH = REPO_ROOT / "MANIFEST.in"
REPO_URL = "https://github.com/triwifarma-commits/sitaka-academic-research-suite"

FORBIDDEN_PACKAGES = frozenset(
    {
        "pydantic",
        "pydantic-core",
        "pydantic-settings",
        "maturin",
        "setuptools-rust",
        "cryptography",
        "orjson",
        "tiktoken",
    }
)

_REQ_NAME_RE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


def _load_pyproject() -> dict[str, Any]:
    return tomllib.loads(PYPROJECT_PATH.read_text(encoding="utf-8"))


def _normalize_dist_name(req_spec: str) -> str:
    match = _REQ_NAME_RE.match(req_spec)
    assert match is not None, f"Unable to parse requirement specifier: {req_spec!r}"
    return re.sub(r"[-_.]+", "-", match.group(1)).lower()


def test_build_system_and_pep639_license_contract() -> None:
    data = _load_pyproject()
    build_sys = data["build-system"]
    requires = build_sys["requires"]

    assert build_sys["build-backend"] == "setuptools.build_meta"
    assert any(r.startswith("setuptools>=77") for r in requires), (
        f"PEP 639 string license requires setuptools>=77.0.3; got {requires!r}"
    )
    assert all(_normalize_dist_name(r) != "wheel" for r in requires), (
        "Legacy 'wheel' should not be pinned in [build-system].requires"
    )

    project = data["project"]
    assert project["license"] == "MIT"
    license_files = project.get("license-files", [])
    assert "LICENSE" in license_files
    assert "THIRD_PARTY_NOTICES.md" in license_files
    for rel_path in license_files:
        assert (REPO_ROOT / rel_path).is_file(), f"Missing license file listed in pyproject.toml: {rel_path}"

    classifiers = project.get("classifiers", [])
    assert not any(c.startswith("License ::") for c in classifiers), (
        "PEP 639 SPDX license should not be duplicated with deprecated License :: trove classifiers"
    )


def test_pep621_metadata_and_single_cli_entry_point() -> None:
    data = _load_pyproject()
    project = data["project"]

    assert project["name"] == "sitaka-academic-research-suite"
    assert project["requires-python"] == ">=3.10"
    assert project["description"]
    assert project["readme"] == {"file": "README.md", "content-type": "text/markdown"}
    assert project["authors"] == [{"name": "Sitaka Academic Research Suite Contributors"}]
    assert len(project["keywords"]) >= 5
    assert "Typing :: Typed" in project["classifiers"]

    urls = project["urls"]
    assert urls["Homepage"] == REPO_URL
    assert urls["Repository"] == REPO_URL
    assert urls["Documentation"] == f"{REPO_URL}/tree/main/docs"
    assert urls["Issues"] == f"{REPO_URL}/issues"

    assert project["scripts"] == {"sitaka-research": "sitaka_research.cli:main"}


def test_version_single_sourced_from_pyproject() -> None:
    pyproject_version = _load_pyproject()["project"]["version"]
    installed_version = importlib_metadata.version("sitaka-academic-research-suite")

    assert sitaka_research.__version__ == pyproject_version
    assert installed_version == pyproject_version


def test_zero_pydantic_and_zero_rust_declared_dependencies() -> None:
    project = _load_pyproject()["project"]
    all_specs: list[str] = list(project.get("dependencies", []))
    for extra_specs in project.get("optional-dependencies", {}).values():
        all_specs.extend(extra_specs)

    declared_names = {_normalize_dist_name(spec) for spec in all_specs}
    leaked = declared_names & FORBIDDEN_PACKAGES
    assert not leaked, f"Forbidden pydantic/Rust dependency found in pyproject.toml: {sorted(leaked)}"

    core_names = {_normalize_dist_name(spec) for spec in project["dependencies"]}
    assert core_names == {"httpx", "python-dotenv", "rich"}


def test_zero_pydantic_in_transitive_runtime_closure() -> None:
    visited: set[str] = set()
    queue: list[str] = ["sitaka-academic-research-suite"]

    while queue:
        dist_name = queue.pop(0)
        if dist_name in visited:
            continue
        visited.add(dist_name)
        try:
            reqs = importlib_metadata.requires(dist_name) or []
        except importlib_metadata.PackageNotFoundError:
            continue
        for req in reqs:
            # Skip optional extras (e.g. '; extra == "dev"')
            if "extra ==" in req or "extra==" in req:
                continue
            dep_name = _normalize_dist_name(req)
            assert dep_name not in {"pydantic", "pydantic-core"}, (
                f"Runtime dependency closure unexpectedly pulls {dep_name!r} via {dist_name!r}"
            )
            if dep_name not in visited:
                queue.append(dep_name)


def test_no_pydantic_imports_in_source_or_scripts() -> None:
    py_files = list((REPO_ROOT / "src" / "sitaka_research").rglob("*.py")) + list(
        (REPO_ROOT / "scripts").glob("*.py")
    )
    assert py_files, "Expected Python source files under src/sitaka_research and scripts/"

    for py_file in py_files:
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("pydantic"), f"Forbidden import in {py_file}: {alias.name}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith("pydantic"), f"Forbidden import in {py_file}: {node.module}"


def test_packaging_hygiene_files() -> None:
    assert (REPO_ROOT / "src" / "sitaka_research" / "py.typed").is_file()

    req_lines = [
        line.strip()
        for line in REQUIREMENTS_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    assert req_lines == ["-e ."], f"requirements.txt must delegate to pyproject.toml via '-e .'; got {req_lines!r}"

    manifest_text = MANIFEST_PATH.read_text(encoding="utf-8")
    for required_rule in ("exclude .env", "prune .venv", "*.bak"):
        assert required_rule in manifest_text, f"MANIFEST.in missing hygiene rule: {required_rule}"


def test_setup_py_ignore_junk_and_gitignore_exclude_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    import importlib.util
    import shutil
    import subprocess
    import sys
    import types

    # Avoid setuptools._distutils_hack assertion inside pytest on Python 3.10.
    fake_setuptools = types.ModuleType("setuptools")
    fake_setuptools.setup = lambda **_kwargs: None  # type: ignore[attr-defined]
    fake_cmd_pkg = types.ModuleType("setuptools.command")
    fake_build_py_mod = types.ModuleType("setuptools.command.build_py")
    fake_build_py_mod.build_py = object  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "setuptools", fake_setuptools)
    monkeypatch.setitem(sys.modules, "setuptools.command", fake_cmd_pkg)
    monkeypatch.setitem(sys.modules, "setuptools.command.build_py", fake_build_py_mod)

    spec = importlib.util.spec_from_file_location("sitaka_root_setup", REPO_ROOT / "setup.py")
    assert spec is not None and spec.loader is not None
    setup_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(setup_mod)

    sample_names = [
        "SKILL.md",
        ".env",
        ".env.example",
        ".env.local",
        ".env.production",
        "sitaka-mcp-bundle.json",
        "config.json.bak.20260101",
        "key.pem",
        "server.key",
        "client.p12",
        "cache.sqlite",
        "id_rsa",
        "credentials.oauth.json",
    ]
    ignored = setup_mod._ignore_junk(str(REPO_ROOT), sample_names)
    assert "SKILL.md" not in ignored
    assert ".env.example" not in ignored
    for secret_file in sample_names[3:]:
        assert secret_file in ignored
    assert ".env" in ignored

    git = shutil.which("git")
    if git is not None and (REPO_ROOT / ".git").exists():
        for should_ignore in (".env", ".env.prod", "test.pem", "test.key", "id_rsa_test", "credentials.json"):
            res = subprocess.run(
                [git, "-C", str(REPO_ROOT), "check-ignore", "--quiet", should_ignore],
                check=False,
            )
            assert res.returncode == 0, f".gitignore must ignore {should_ignore!r}"
        ex = subprocess.run(
            [git, "-C", str(REPO_ROOT), "check-ignore", "--quiet", ".env.example"],
            check=False,
        )
        assert ex.returncode != 0, ".env.example must remain tracked/unignored"
