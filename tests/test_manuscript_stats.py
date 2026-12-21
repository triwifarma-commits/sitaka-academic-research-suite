"""Lightweight unit tests for skills/sitaka-publish/scripts/manuscript_stats.py."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = REPO_ROOT / "skills" / "sitaka-publish" / "scripts" / "manuscript_stats.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("manuscript_stats", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_dual_counts_footnotes_and_dashes(tmp_path: Path) -> None:
    mod = _load_module()
    md = tmp_path / "sample.md"
    md.write_text(
        "# Sample Title\n\n"
        "## Abstract\n\n"
        "This abstract has six words total.\n\n"
        "**Keywords:** ethics, law, history\n\n"
        "## Abstrak\n\n"
        "Abstrak ini berisi lima kata.\n\n"
        "**Kata Kunci:** etika; hukum\n\n"
        "## Introduction\n\n"
        "Body prose — with em dash and pages 12–15 plus word – en dash.[^1]\n\n"
        "| Col A | Col B |\n"
        "| :--- | :--- |\n"
        "| 1 | 2 |\n\n"
        "[^1]: First footnote text.\n\n"
        "## References\n\n"
        "Smith, A. (2024). Title. *Journal of Ethics*. https://doi.org/10.1000/xyz\n",
        encoding="utf-8",
    )

    stats = mod.analyze(md)
    assert stats["title"] == "Sample Title"
    assert stats["abstract_en_words"] == 6
    assert stats["abstract_id_words"] == 5
    assert stats["keywords_counts"] == [3, 2]
    assert stats["footnotes_inline"] == 1
    assert stats["footnotes_defs"] == 1
    assert stats["footnotes_missing_defs"] == []
    assert stats["footnotes_unused_defs"] == []
    assert stats["tables_count"] == 1
    assert stats["em_dash_count"] == 1
    assert stats["prose_en_dash_count"] == 1
    assert stats["references_count"] == 1
    assert stats["ref_heuristics_flags"] == []


def test_blinding_leaks_and_ref_heuristics(tmp_path: Path) -> None:
    mod = _load_module()
    md = tmp_path / "blinded.md"
    md.write_text(
        "# Blinded Draft\n\n"
        "Contact: author@example.edu ORCID 0000-0002-1825-0097 Grant No. 123.\n"
        "[FILL: add funding info after acceptance]\n\n"
        "## References\n\n"
        "Doe, J. (2023). Study A. *DergiPark*. https://example.org/a\n\n"
        "Roe, R. (2020). Study B. *Jurnal Pengabdian Masyarakat*. https://doi.org/10.1000/b\n",
        encoding="utf-8",
    )

    stats = mod.analyze(md)
    assert "author@example.edu" in stats["blinding_leaks"]
    assert "0000-0002-1825-0097" in stats["blinding_leaks"]
    assert any("grant no" in leak.lower() for leak in stats["blinding_leaks"])
    assert not any("FILL" in leak for leak in stats["blinding_leaks"])
    assert stats["ref_non_doi_urls"] == 1
    assert len(stats["ref_heuristics_flags"]) == 2


def test_cli_json_output(tmp_path: Path) -> None:
    md = tmp_path / "cli_sample.md"
    md.write_text("# CLI Test\n\nBody text.\n", encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), str(md), "--json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["file"] == "cli_sample.md"
    assert payload["title"] == "CLI Test"
