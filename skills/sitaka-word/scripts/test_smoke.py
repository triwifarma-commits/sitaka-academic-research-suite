# /// script
# requires-python = ">=3.9"
# dependencies = ["lxml", "python-docx"]
# ///
"""Smoke & regression suite for /sitaka-word."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from lxml import etree

SCRIPT = Path(__file__).parent / "sitaka_word.py"


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    cmd = [sys.executable, str(SCRIPT), *args]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise AssertionError(
            f"Command failed ({proc.returncode}): {' '.join(cmd)}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
    return proc


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        td = Path(tmp)

        # 1. list-presets
        lp = run_cli("list-presets")
        assert "journal-intl" in lp.stdout and "book-arabic-rtl" in lp.stdout

        # 2. compile multi-chapter + dedup + zero-orphan
        ch1 = td / "ch1.md"
        ch2 = td / "ch2.md"
        ch1.write_text(
            "# Judul Uji\n\n"
            "## I. Pendahuluan\n\n"
            "المَادَّةُ مُهِمَّةٌ وَلَكِنَّ الطَّرِيقَةَ أَهَمُّ\n\n"
            "Klaim *penting* dan **tegas** dengan catatan kaki.[^1]\n\n"
            "[^1]: Penulis Satu, *Buku Uji* (Jakarta: Pustaka, 2024), hlm. 10.\n\n"
            "## Daftar Pustaka (Chicago Notes & Bibliography Style)\n\n"
            "Zarkasyi, Imam. *Diktat*. 1990.\n\n"
            "Alpha, Budi. *Riset*. 2020.\n",
            encoding="utf-8",
        )
        ch2.write_text(
            "## II. Pembahasan\n\n"
            "Pembahasan lanjutan dengan tabel dan catatan kaki kedua.[^2]\n\n"
            "| Aspek | Nilai |\n"
            "| :--- | :--- |\n"
            "| Akurasi | **99%** |\n"
            "| Cakupan | *Lengkap* |\n\n"
            "[^2]: Budi Alpha, *Riset* (Bandung: Penerbit, 2020), hlm. 5.\n\n"
            "## Daftar Pustaka\n\n"
            "Alpha, Budi. *Riset*. 2020.\n\n"
            "Zarkasyi, Abdullah Syukri. *Manajemen*. 2005.\n",
            encoding="utf-8",
        )
        compiled = td / "compiled.md"
        cmp_res = run_cli("compile", str(ch1), str(ch2), "-o", str(compiled))
        assert "missing=[]" in cmp_res.stdout and "orphan=[]" in cmp_res.stdout
        assert "3 deduplicated" in cmp_res.stdout

        # 3. md-to-docx (--blind, default journal-intl) -> strict gate must PASS
        out_blind = td / "out_blind.docx"
        run_cli("md-to-docx", str(compiled), str(out_blind), "--blind")
        doc = Document(str(out_blind))
        assert doc.core_properties.author == "", "blind mode must scrub author metadata"
        assert len(doc.tables) == 1

        # Verify native word/footnotes.xml & references
        with zipfile.ZipFile(out_blind) as zf:
            assert "word/footnotes.xml" in zf.namelist()
            fn_root = etree.fromstring(zf.read("word/footnotes.xml"))
            real_fns = [
                el for el in fn_root.findall(qn("w:footnote"))
                if el.get(qn("w:type")) not in ("separator", "continuationSeparator")
            ]
            assert len(real_fns) == 2, f"expected 2 footnotes, got {len(real_fns)}"
            doc_root = etree.fromstring(zf.read("word/document.xml"))
            refs = doc_root.findall(".//" + qn("w:footnoteReference"))
            assert len(refs) == 2, f"expected 2 footnoteReferences, got {len(refs)}"

        # 4. Prefix-match bibliography hanging indent
        in_bib = False
        bib_checked = 0
        for p in doc.paragraphs:
            if p.text.strip().lower().startswith("daftar pustaka"):
                in_bib = True
                continue
            if in_bib and p.text.strip():
                bib_checked += 1
                assert p.paragraph_format.left_indent.cm >= 0.9
                assert p.paragraph_format.first_line_indent.cm <= -0.9
        assert bib_checked == 3, f"expected 3 bib entries, got {bib_checked}"

        # 5. Suffix heading directly without compile
        out_suffix = td / "out_suffix.docx"
        run_cli("md-to-docx", str(ch1), str(out_suffix), "--author", "Tri Wi Farma")
        doc_s = Document(str(out_suffix))
        assert doc_s.core_properties.author == "Tri Wi Farma"

        # 6. audit & extract
        aud = run_cli("audit", str(out_blind))
        assert "Status: HEALTHY" in aud.stdout
        ext = run_cli("extract", str(out_blind), "--format", "md")
        assert "Pendahuluan" in ext.stdout

    print("ALL SITAKA-WORD SMOKE TESTS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
