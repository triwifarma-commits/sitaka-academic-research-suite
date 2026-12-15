"""Minimal setuptools hook to bundle Sitaka skills, GSD workflows, MCP templates, and docs into wheels."""

from __future__ import annotations

import shutil
from pathlib import Path

from setuptools import setup
from setuptools.command.build_py import build_py

_ROOT = Path(__file__).resolve().parent
_ASSET_FILES = ("SKILL.md", ".env.example")
_ASSET_DIRS = ("skills", "gsd", "mcp", "docs")


_EXCLUDED_EXACT = frozenset(
    {
        "__pycache__",
        "node_modules",
        ".git",
        ".venv",
        ".DS_Store",
        "Thumbs.db",
        "sitaka-mcp-bundle.json",
        ".env",
    }
)
_EXCLUDED_SUFFIXES = (
    ".pyc",
    ".pyo",
    ".bak",
    ".pem",
    ".key",
    ".p12",
    ".pfx",
    ".log",
    ".sqlite",
    ".sqlite3",
    ".sqlite-wal",
    ".sqlite-shm",
    ".db",
)


def _ignore_junk(_src: str, names: list[str]) -> set[str]:
    ignored: set[str] = set()
    for n in names:
        low = n.lower()
        if (
            n in _EXCLUDED_EXACT
            or (n.startswith(".env.") and n != ".env.example")
            or low.endswith(_EXCLUDED_SUFFIXES)
            or ".bak." in low
            or low.startswith("id_rsa")
            or (low.startswith("credentials") and low.endswith(".json"))
        ):
            ignored.add(n)
    return ignored


class _BuildPyWithAssets(build_py):
    def run(self) -> None:
        super().run()
        assets_dst = Path(self.build_lib) / "sitaka_research" / "_assets"
        if assets_dst.exists():
            shutil.rmtree(assets_dst)
        assets_dst.mkdir(parents=True, exist_ok=True)

        for fname in _ASSET_FILES:
            src = _ROOT / fname
            if src.is_file():
                shutil.copy2(src, assets_dst / fname)

        for dname in _ASSET_DIRS:
            src_dir = _ROOT / dname
            if src_dir.is_dir():
                shutil.copytree(src_dir, assets_dst / dname, ignore=_ignore_junk)


setup(cmdclass={"build_py": _BuildPyWithAssets})
