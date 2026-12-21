"""Unit tests for skills/sitaka-extract/scripts/academic_helper.py."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

HELPER_PATH = (
    Path(__file__).resolve().parents[1]
    / "skills"
    / "sitaka-extract"
    / "scripts"
    / "academic_helper.py"
)


def _load_helper():
    spec = importlib.util.spec_from_file_location("academic_helper", HELPER_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _make_paper(base: Path, name: str, text: str, num_pages: int, title: str, doi: str) -> Path:
    pdir = base / name
    proc = pdir / "processed"
    proc.mkdir(parents=True)
    (proc / "main.txt").write_text(text, encoding="utf-8")
    (proc / "paper_manifest.json").write_text(
        json.dumps({"pdfs": [{"num_pages": num_pages, "tables": [], "figures": []}]}),
        encoding="utf-8",
    )
    (pdir / "logs.json").write_text(
        json.dumps({"title": title, "doi": doi}),
        encoding="utf-8",
    )
    return pdir


def test_sanitize_and_clean_reflow(tmp_path: Path) -> None:
    helper = _load_helper()
    raw = (
        "--- PAGE 1 START ---\n"
        "Downloaded from https://example.org/pdf by guest\n\n"
        "Recent work in educa\ufffetion and learn\u00ading shows\n\n"
        "strong\u2003evidence for human-\n\n"
        "centred design in modern classrooms.\n"
        "--- PAGE 1 END ---\n"
    )
    pdir = _make_paper(tmp_path, "paper_full", raw, 1, "Sample Paper", "10.1000/test1")
    rc = helper.main(["clean", str(pdir)])
    assert rc == 0

    out = (pdir / "processed" / "artikel_bersih.md").read_text(encoding="utf-8")
    assert out.startswith("---\n")
    assert 'doi: "10.1000/test1"' in out
    assert "\ufffe" not in out
    assert "\u00ad" not in out
    assert "\u2003" not in out
    assert "education and learning shows strong evidence" in out
    assert "humancentred design in modern classrooms." in out
    assert "Downloaded from" not in out


def test_check_classifies_full_preview_scanned(tmp_path: Path, capsys) -> None:
    helper = _load_helper()
    full_body = ("--- PAGE 1 START ---\n" + ("Academic findings on pedagogy. " * 120) + "\nReferences\n--- PAGE 1 END ---\n")
    preview_body = "--- PAGE 1 START ---\nbookpreview-pdf sample chapter\n" + ("Excerpt text. " * 80) + "\n--- PAGE 1 END ---\n"
    scanned_body = "--- PAGE 1 START ---\n   \n--- PAGE 1 END ---\n"

    _make_paper(tmp_path, "doi_full", full_body, 1, "Full Article", "10.1000/full")
    _make_paper(tmp_path, "doi_prev", preview_body, 1, "Book Preview", "10.1000/prev")
    _make_paper(tmp_path, "doi_scan", scanned_body, 1, "Scanned PDF", "10.1000/scan")

    rc = helper.main(["check", str(tmp_path)])
    assert rc == 0
    out = capsys.readouterr().out
    assert "`doi_full`" in out and "`full_text`" in out
    assert "`doi_prev`" in out and "`preview_suspected`" in out
    assert "`doi_scan`" in out and "`scanned_or_ocr_needed`" in out


def test_find_cross_line_and_skips_yaml(tmp_path: Path, capsys) -> None:
    helper = _load_helper()
    raw = (
        "--- PAGE 1 START ---\n"
        "Education as the practice\n\n"
        "of freedom transforms the classroom.\n"
        "--- PAGE 1 END ---\n"
    )
    pdir = _make_paper(
        tmp_path,
        "doi_hooks",
        raw,
        1,
        "Teaching to Transgress: Practice of Freedom",
        "10.1000/hooks",
    )
    assert helper.main(["clean", str(pdir)]) == 0
    capsys.readouterr()

    rc = helper.main(["find", str(tmp_path), "practice of freedom", "--max", "5"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "(hlm 1)" in out
    assert "(hlm ?)" not in out
    assert "TOTAL_HITS=1" in out
