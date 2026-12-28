"""Tests for Sitaka authoring & publishing scripts (sitaka_metrics.py & sitaka_word.py)."""

from __future__ import annotations

import importlib.util
import json
import py_compile
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
METRICS_SCRIPT = REPO_ROOT / "skills" / "sitaka-polish" / "scripts" / "sitaka_metrics.py"
DOCX_SCRIPT = REPO_ROOT / "skills" / "sitaka-word" / "scripts" / "sitaka_word.py"


def _run_metrics(args: list[str], stdin_text: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(METRICS_SCRIPT), *args],
        input=stdin_text,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def test_sitaka_metrics_help_and_presets(tmp_path: Path) -> None:
    help_res = _run_metrics(["--help"])
    assert help_res.returncode == 0
    assert "akademik" in help_res.stdout
    assert "semiformal" in help_res.stdout

    sample_id = (
        "# Pendahuluan\n\n"
        "Penelitian ini menguji efisiensi panel surya pada suhu operasi tinggi. "
        "Pengukuran dilakukan pada tiga lokasi uji dengan intensitas cahaya yang berbeda "
        "selama enam bulan berturut-turut sehingga pola degradasi termal dapat diamati secara objektif.\n\n"
        "Namun, pada tahap awal saya menemukan perbedaan pembacaan sensor yang cukup lebar — "
        "bukan sekadar kesalahan kalibrasi, melainkan pergeseran nilai acuan akibat kelembapan udara.\n"
    )
    sample_file = tmp_path / "draft_id.md"
    sample_file.write_text(sample_id, encoding="utf-8")

    res_acad = _run_metrics([str(sample_file), "--preset", "akademik"])
    assert res_acad.returncode == 0, res_acad.stderr
    assert "Rerata panjang kalimat" in res_acad.stdout
    # Academic preset should detect first-person 'saya' and anticipatory negation
    assert "saya" in res_acad.stdout.lower()

    res_semi = _run_metrics([str(sample_file), "--preset", "semiformal"])
    assert res_semi.returncode == 0, res_semi.stderr
    assert "Rerata panjang kalimat" in res_semi.stdout


def test_sitaka_word_help() -> None:
    runner = _docx_runner_cmd()
    if runner is None:
        pytest.skip("Neither python-docx/lxml nor uv is available in this test environment")
    res = subprocess.run(
        [*runner, str(DOCX_SCRIPT), "md-to-docx", "--help"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert res.returncode == 0, res.stderr
    assert "--author" in res.stdout
    assert "--affiliation" in res.stdout
    assert "--email" in res.stdout
    assert "--blind" in res.stdout
    assert "--no-verify" in res.stdout


def _docx_runner_cmd() -> list[str] | None:
    if importlib.util.find_spec("docx") is not None and importlib.util.find_spec("lxml") is not None:
        return [sys.executable]
    uv = shutil.which("uv")
    if uv:
        return [uv, "run", "--with", "python-docx", "--with", "lxml", "python"]
    return None


def test_sitaka_word_named_and_blinded(tmp_path: Path) -> None:
    runner = _docx_runner_cmd()
    if runner is None:
        pytest.skip("Neither python-docx/lxml nor uv is available in this test environment")

    sample_md = tmp_path / "manuscript.md"
    sample_md.write_text(
        "# Comparative Study of Citation Integrity\n\n"
        "## Abstract\n\n"
        "This study evaluates *citation verification* with **strict zero-hallucination** gates.[^1]\n\n"
        "**Keywords:** scholarly metadata, verification, ***citation integrity***\n\n"
        "## 1. Introduction\n\n"
        "Academic workflows require verifiable references across open indices.\n\n"
        "- Primary evidence from peer-reviewed repositories.\n"
        "* Secondary **metadata** cross-checks across open registries.\n\n"
        "**Table 1. Comparison of Verification Gates**\n\n"
        "| Gate | Focus | Threshold |\n"
        "|---|---|---|\n"
        "| Gate 1 | *Domain **isolation*** | Strict |\n"
        "| Gate 2 | Metadata | Canonical DOI |\n\n"
        "[^1]: A. Smith, *Open Scholarly Metadata* (London: Press, 2024), 12.\n\n"
        "## References\n\n"
        "Smith, A. (2024). *Open scholarly metadata*. Journal of Information Science, 12(1), 1-14.\n",
        encoding="utf-8",
    )

    named_docx = tmp_path / "named.docx"
    res_named = subprocess.run(
        [
            *runner,
            str(DOCX_SCRIPT),
            "md-to-docx",
            str(sample_md),
            str(named_docx),
            "--author",
            "Jane Researcher",
            "--affiliation",
            "Department of Information Science",
            "--email",
            "jane@example.edu",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert res_named.returncode == 0, res_named.stdout + "\n" + res_named.stderr
    assert named_docx.is_file()
    assert "Verification gate         : PASS" in res_named.stdout
    assert "Raw markers left          : 0" in res_named.stdout
    assert "Footnotes (MD/XML/refs)   : 1 / 1 / 1" in res_named.stdout

    blinded_docx = tmp_path / "blinded.docx"
    res_blinded = subprocess.run(
        [*runner, str(DOCX_SCRIPT), "md-to-docx", str(sample_md), str(blinded_docx), "--blind"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert res_blinded.returncode == 0, res_blinded.stdout + "\n" + res_blinded.stderr
    assert blinded_docx.is_file()
    assert "author/injected=0" in res_blinded.stdout
    assert "Verification gate         : PASS" in res_blinded.stdout


def test_sitaka_audit_and_extract_scripts_compile() -> None:
    audit_scripts = sorted((REPO_ROOT / "skills" / "sitaka-audit" / "scripts").glob("*.py"))
    extract_scripts = sorted((REPO_ROOT / "skills" / "sitaka-extract" / "scripts").glob("*.py"))
    assert len(audit_scripts) == 11, f"Expected 11 audit scripts, found {len(audit_scripts)}"
    assert len(extract_scripts) == 15, f"Expected 15 extract scripts, found {len(extract_scripts)}"
    for script in (*audit_scripts, *extract_scripts):
        py_compile.compile(str(script), doraise=True)


def test_security_hardening_in_audit_and_extract_scripts(
    tmp_path: Path, capsys, monkeypatch: pytest.MonkeyPatch
) -> None:
    import types
    import zipfile

    def _ensure_stub(name: str, attrs: dict | None = None) -> types.ModuleType:
        mod = types.ModuleType(name)
        for k, v in (attrs or {}).items():
            setattr(mod, k, v)
        monkeypatch.setitem(sys.modules, name, mod)
        return mod

    audit_dir = str(REPO_ROOT / "skills" / "sitaka-audit" / "scripts")
    extract_dir = str(REPO_ROOT / "skills" / "sitaka-extract" / "scripts")

    if importlib.util.find_spec("anyascii") is None:
        _ensure_stub("anyascii", {"anyascii": lambda s: str(s)})
    if importlib.util.find_spec("jsonschema") is None:
        _ensure_stub("jsonschema")
    if importlib.util.find_spec("polite_http") is None:
        http_client_stub = _ensure_stub("polite_http.http_client", {"HttpError": RuntimeError, "HttpClient": object})
        _ensure_stub("polite_http", {"http_client": http_client_stub})

    monkeypatch.syspath_prepend(audit_dir)
    lookup_refs = importlib.import_module("lookup_refs")
    lookup_refs.OPENALEX_API_KEY = "oa_secret_abc123"
    redacted = lookup_refs._redact_url_secrets(
        "HTTP 429 https://api.openalex.org/works?api_key=oa_secret_abc123 Authorization: Bearer tok_999"
    )
    assert "oa_secret_abc123" not in redacted
    assert "tok_999" not in redacted
    assert "api_key=***" in redacted
    assert "Authorization: Bearer ***" in redacted

    if importlib.util.find_spec("etils") is None:
        epath_stub = _ensure_stub("etils.epath", {"Path": Path, "PathLike": Path | str})
        _ensure_stub("etils", {"epath": epath_stub})
    if "pdfplumber" not in sys.modules and importlib.util.find_spec("pdfplumber") is None:
        pdf_sub = _ensure_stub("pdfplumber.pdf")
        _ensure_stub("pdfplumber", {"pdf": pdf_sub})
    if "striprtf" not in sys.modules and importlib.util.find_spec("striprtf") is None:
        _ensure_stub("striprtf", {"striprtf": object()})
    for pkg in ("pypdfium2", "pandas", "openpyxl", "office_oxide", "xlrd"):
        if pkg not in sys.modules and importlib.util.find_spec(pkg) is None:
            _ensure_stub(pkg)

    monkeypatch.syspath_prepend(extract_dir)
    if sys.version_info >= (3, 11):
        paper = importlib.import_module("paper")
        assert paper.TargetPaper(name_by="title", title="..").dirname == "paper"
        with pytest.raises(ValueError, match="Invalid output filename"):
            paper._get_unique_path(tmp_path, "../escape.pdf")

    process_paper = importlib.import_module("process_paper")

    # Oversized zip archive (> 250 MiB metadata size or > 2000 files) must be skipped
    big_zip = tmp_path / "src" / "many.zip"
    big_zip.parent.mkdir(parents=True)
    with zipfile.ZipFile(big_zip, "w") as zf:
        for idx in range(process_paper._MAX_ARCHIVE_FILES + 1):
            zf.writestr(f"f_{idx}.txt", "x")
    unpack_root = tmp_path / "unpacked"
    unpack_root.mkdir()
    (big_zip.parent / "rusak.zip").write_bytes(b"bukan zip")
    (big_zip.parent / "rusak.tar").write_bytes(b"bukan tar")
    skipped: list[dict] = []
    unpacked = process_paper._unpack_archives(str(big_zip.parent), str(unpack_root), skipped)
    assert unpacked == []
    assert {Path(e["file_path"]).name for e in skipped} == {"many.zip", "rusak.zip", "rusak.tar"}
    assert "maximum file count" in capsys.readouterr().out


MENDELEY_SCRIPTS = REPO_ROOT / "skills" / "sitaka-mendeley" / "scripts"
MENDELEY_BIB = r"""
@book{smith2024, author={Smith, John}, title={The Book \& Co}, publisher={Press}, year={2024}}
@article{jones2022, author={Jones, Amy and Lee, Bo}, title={An Article}, journal={Journal X}, pages={10--20}, year={2022}}
@book{who2020, author={{World Health Organization}}, title={Guide}, publisher={WHO}, year={2020}}
@book{muller2019, author={M{\"u}ller, J.}, title={Caf{\'e}}, publisher={P}, year={2019}}
"""
MENDELEY_DRAFT = """# Test

First [@smith2024, p. 12]. Again [@smith2024, p. 15]. Quoted “abc.” [@jones2022, p. 11] Back [@smith2024, p. 20].
Smith et al. [@who2020] menulis. End [@muller2019].

```text
[@smith2024].
```

Inline `[@jones2022].` code.
"""


def _run_mendeley(script: str, *args: object) -> subprocess.CompletedProcess[str]:
    if shutil.which("uv") is None:
        pytest.skip("uv is required to run PEP 723 scripts")
    return subprocess.run(
        ["uv", "run", "--script", str(MENDELEY_SCRIPTS / script), *map(str, args)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def _mendeley_inputs(tmp_path: Path, draft: str = MENDELEY_DRAFT) -> list[object]:
    (tmp_path / "refs.bib").write_text(MENDELEY_BIB, encoding="utf-8")
    (tmp_path / "draft.md").write_text(draft, encoding="utf-8")
    return ["--input", tmp_path / "draft.md", "--refs", tmp_path / "refs.bib", "--strict"]


def test_csl_cite_note_style_with_citeomatic_fields(tmp_path: Path) -> None:
    out = tmp_path / "out.docx"
    res = _run_mendeley(
        "csl_cite.py", *_mendeley_inputs(tmp_path), "--style", "campus-id-classic.csl",
        "--word-field", "csl", "--mendeley-user-id", "test-user", "--out", out,
    )  # fmt: skip
    assert res.returncode == 0, res.stdout + res.stderr
    text = (tmp_path / "out_resolved.md").read_text(encoding="utf-8")
    assert "First.[^1] Again.[^2] Quoted “abc.”[^3] Back.[^4]" in text
    assert "```text\n[@smith2024].\n```" in text and "`[@jones2022].`" in text
    assert "[^2]: *Ibid.*, hlm. 15." in text
    assert "[^4]: Smith, *op. cit.*, hlm. 20." in text
    bibliography = text.split("## Daftar Pustaka")[1]
    order = [bibliography.index(name) for name in ("Jones", "Müller", "Smith", "World Health Organization")]
    assert order == sorted(order), "bibliography must follow the style's sort order"
    assert "Café" in bibliography and "The Book & Co" in bibliography

    with zipfile.ZipFile(out) as zf:
        notes = zf.read("word/footnotes.xml").decode("utf-8")
        body = zf.read("word/document.xml").decode("utf-8")
        props = zf.read("docProps/custom.xml").decode("utf-8")
    assert notes.count("ADDIN CSL_CITATION") == 6 and "ADDIN CSL_CITATION" not in body
    assert body.count("ADDIN Mendeley Bibliography CSL_BIBLIOGRAPHY ") == 1
    assert "test-user" in props and "Mendeley Citation Style_1" in props
    assert len(set(re.findall(r"uuid=([0-9a-f-]{36})", notes))) == 4, "one stable document ID per source"


def test_csl_cite_intext_punctuation_and_strict_gate(tmp_path: Path) -> None:
    out = tmp_path / "apa.md"
    args = _mendeley_inputs(tmp_path)
    res = _run_mendeley("csl_cite.py", *args, "--style", "apa-7th.csl", "--mode", "md-only", "--out", out)
    assert res.returncode == 0, res.stdout + res.stderr
    text = out.read_text(encoding="utf-8")
    assert "Quoted “abc” (Jones & Lee, 2022, p. 11). Back" in text
    assert "Smith et al. (World Health Organization, 2020) menulis." in text

    args = _mendeley_inputs(tmp_path, "Known [@smith2024]. Unknown [@ghost1999]. Odd [see @smith2024].\n")
    res = _run_mendeley("csl_cite.py", *args, "--mode", "md-only", "--out", out)
    assert res.returncode == 3, res.stdout + res.stderr
    report = json.loads(res.stdout)
    assert report["missing_refs"] == ["ghost1999"] and report["unparsed_markers"] == 1
    assert "[MISSING_REF: ghost1999]" in out.read_text(encoding="utf-8")


def test_audit_url_checks_match_host_not_substring(monkeypatch: pytest.MonkeyPatch) -> None:
    from unittest.mock import MagicMock

    for name in ("pypdfium2", "pypdfium2.raw", "anyascii", "jsonschema"):
        if name.startswith("pypdfium2") or importlib.util.find_spec(name) is None:
            monkeypatch.setitem(sys.modules, name, MagicMock())
    monkeypatch.syspath_prepend(str(REPO_ROOT / "skills" / "sitaka-audit" / "scripts"))
    # Drop the modules afterwards so the stubs do not leak into other tests.
    for name in ("pdf_to_markdown", "compare_refs", "verify_refs_utils", "text_utils", "env_utils"):
        monkeypatch.setitem(sys.modules, name, None)
        del sys.modules[name]
    pdf_to_markdown = importlib.import_module("pdf_to_markdown")
    compare_refs = importlib.import_module("compare_refs")

    for uri, label in {
        "https://arxiv.org/abs/2401.00001": "arXiv",
        "https://export.arxiv.org/abs/2401.00001": "arXiv",
        "https://DOI.org/10.1000/x": "DOI",
        "https://dx.doi.org/10.1000/x": "DOI",
        "doi:10.1000/x": "DOI",
        "https://ui.adsabs.harvard.edu/abs/2025ApJ": "ADS",
        "https://situs.com/?ref=arxiv.org": "link",
        "https://arxiv.org.situs.com/abs/1": "link",
        "https://notarxiv.org/abs/1": "link",
        "https://situs.com/doi.org/10.1000/x": "link",
        "http://[broken": "link",
    }.items():
        assert pdf_to_markdown._format_uri_markdown_link(uri) == f"[{label}]({uri})"
    assert pdf_to_markdown._should_skip_uri("https://orcid.org/0000-0001")
    assert not pdf_to_markdown._should_skip_uri("https://situs.com/?ref=orcid.org")

    for fid, expected in {
        "https://openalex.org/W1": True,
        "https://api.openalex.org/works/W1": True,
        "openalex.org/W1": True,
        "https://situs.com/?ref=openalex.org/W1": False,
        "https://notopenalex.org/W1": False,
    }.items():
        assert bool(compare_refs._OPENALEX_URL_PAT.match(fid)) is expected


def test_csl_cite_unclosed_citation_group_does_not_hang() -> None:
    source = (MENDELEY_SCRIPTS / "csl_cite.py").read_text(encoding="utf-8")
    patterns = re.findall(r'^(?:CITE_GROUP_RE = re\.compile\(|CITE = )r"(.+?)"\)?$', source, re.M)
    assert len(patterns) == 2
    group = "[@smith2020" + "; @jones2021, p. 5" * 30
    code = "import re, sys; sys.exit(re.search(sys.argv[1], sys.argv[2]) is not None)"
    for pattern in patterns:
        # A child process, because a backtracking regex cannot be interrupted in-process.
        assert subprocess.run([sys.executable, "-c", code, pattern, group], timeout=20, check=False).returncode == 0
        assert re.search(pattern, f"x {group}] y").group(0) == f"{group}]"


def test_csl_cite_docx_only_preserves_input_and_existing_footnotes(tmp_path: Path) -> None:
    args = _mendeley_inputs(tmp_path, "Plain [@smith2024].\n")
    noted = tmp_path / "noted.docx"
    assert _run_mendeley("csl_cite.py", *args, "--out", noted).returncode == 0
    before = noted.read_bytes()
    docx_args = ["--input", noted, "--refs", tmp_path / "refs.bib", "--mode", "docx-only"]
    res = _run_mendeley("csl_cite.py", *docx_args)
    assert res.returncode == 1 and "already has footnotes" in res.stderr
    assert not (tmp_path / "noted_cited.docx").exists()
    res = _run_mendeley("csl_cite.py", *docx_args, "--out", noted)
    assert res.returncode == 1 and "overwrite" in res.stderr
    assert noted.read_bytes() == before


def test_extract_mendeley_uid(tmp_path: Path) -> None:
    sample = tmp_path / "sample.docx"
    with zipfile.ZipFile(sample, "w") as zf:
        zf.writestr(
            "docProps/custom.xml",
            '<Properties xmlns:vt="urn:vt"><property name="Mendeley Unique User Id_1"><vt:lpwstr>uid-1</vt:lpwstr></property></Properties>',
        )
    res = _run_mendeley("extract_mendeley_uid.py", sample)
    assert res.returncode == 0 and "uid-1" in res.stdout, res.stderr
    assert "mendeley_profile.json" in (MENDELEY_SCRIPTS / "extract_mendeley_uid.py").read_text(encoding="utf-8")


WORD_GATE_DRIVER = r'''
import contextlib, importlib.util, io, json, sys
from pathlib import Path
from docx import Document

script, work = Path(sys.argv[1]), Path(sys.argv[2])
spec = importlib.util.spec_from_file_location("sitaka_word", script)
word = sys.modules["sitaka_word"] = importlib.util.module_from_spec(spec)
spec.loader.exec_module(word)
calls = []
real_verify = word.verify_sitaka_word
def spy(*args, **kwargs):
    report = real_verify(*args, **kwargs)
    calls.append((args, kwargs, report))
    return report
word.verify_sitaka_word = spy

def quick(source, preset, *extra):
    out = work / f"{source}-{preset}.docx"
    sys.argv = ["sitaka_word.py", "quick", str(work / f"{source}.md"), preset, "-o", str(out), "--no-audit", *extra]
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        code = word.main()
    return out, code, calls[-1]

result = {"presets": {}, "damaged": {}}
for preset in word.load_presets():
    for source in ("rich", "arabic"):
        _, code, (_, _, report) = quick(source, preset)
        failed = [name for name, ok in report["checks"].items() if not ok]
        diff = report["docx_total_content_words"] - report["md_words"]
        result["presets"][f"{source}/{preset}"] = [code, failed, diff]

out, code, (args, kwargs, _) = quick("rich", "thesis-id", "--author", "Jane Q. Researcher")
result["author_exit"] = code
for name in ("lost", "duplicated"):
    doc = Document(str(out))
    target = next(p for p in doc.paragraphs if p.text.startswith("Alpha beta"))
    target.runs[0].text = "" if name == "lost" else target.runs[0].text * 2
    damaged = work / f"{name}.docx"
    doc.save(str(damaged))
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        result["damaged"][name] = real_verify(args[0], damaged, **kwargs)["checks"]["words_preserved"]
print(json.dumps(result))
'''


def test_sitaka_word_gate_passes_every_preset_and_still_catches_damage(tmp_path: Path) -> None:
    runner = _docx_runner_cmd()
    if runner is None:
        pytest.skip("Neither python-docx/lxml nor uv is available in this test environment")
    (tmp_path / "rich.md").write_text(
        "# BAB I Pendahuluan Umum\n\n<!-- editor note that must stay out of the document -->\n\n"
        "Alpha beta gamma delta.\n\nTabel: Judul tabel\n\n| A | B |\n|---|---|\n| satu | dua tiga |\n\n"
        "> [!NOTE]\n> Isi kotak.\n\n***\n\n## Latar\n\n1. Butir satu\n\n### Sub\n\nTeks.\n\n"
        "# Metode\n\n## Daftar Pustaka\n\nSmith. *Book*. Press, 2024.\n",
        encoding="utf-8",
    )
    (tmp_path / "arabic.md").write_text(
        "# مقدمة عامة\n\nهذا نص عربي للتجربة.[^1]\n\nTabel: جدول التجربة\n\n| أ | ب |\n|---|---|\n| واحد | اثنان |\n\n"
        "## References\n\nSmith. *Book*. Press, 2024.\n\n[^1]: Smith, *Book*, 12.\n",
        encoding="utf-8",
    )
    driver = tmp_path / "driver.py"
    driver.write_text(WORD_GATE_DRIVER, encoding="utf-8")
    res = subprocess.run(
        [*runner, str(driver), str(DOCX_SCRIPT), str(tmp_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert res.returncode == 0, res.stdout + res.stderr
    result = json.loads(res.stdout.strip().splitlines()[-1])
    assert len(result["presets"]) == 20
    assert {key: val for key, val in result["presets"].items() if val != [0, [], 0]} == {}
    assert result["author_exit"] == 0
    assert result["damaged"] == {"lost": False, "duplicated": False}


WORD_BIB_DRIVER = WORD_GATE_DRIVER.split("result = {")[0] + r'''
def bib_pages(doc):
    return [p.text for p in doc.paragraphs if word.is_bib_heading(p.text)]

arabic = ["المصادر والمراجع", "المراجع", "المصادر", "قائمة المصادر والمراجع", "ثبت المصادر والمراجع", "المَراجِع"]
result = {
    "heading": {h: word.is_bib_heading(h) for h in [*arabic, "الفصل الخامس: المراجع"]},
    "not_heading": {h: word.is_bib_heading(h) for h in ["المراجعة الأدبية", "المصادر التاريخية للفقه"]},
    "own": {}, "scaffold": {},
}
presets = [name for name, cfg in word.load_presets().items() if "book" in name or cfg.get("typography", {}).get("rtl")]
for preset in presets:
    for i, heading in enumerate(["Daftar Pustaka", "References", *arabic]):
        (work / f"own{i}.md").write_text(f"# Alpha\n\nTeks isi.\n\n# {heading}\n\nSmith. *Book*. Press, 2024.\n", encoding="utf-8")
        out, code, (_, _, report) = quick(f"own{i}", preset)
        doc = Document(str(out))
        entry = next(p for p in doc.paragraphs if p.text.startswith("Smith"))
        hanging = entry.paragraph_format.first_line_indent.cm <= -0.5
        failed = [name for name, ok in report["checks"].items() if not ok]
        diff = report["docx_total_content_words"] - report["md_words"]
        result["own"][f"{preset}/{heading}"] = [code, failed, diff, len(bib_pages(doc)), hanging]
    (work / "none.md").write_text("# Alpha\n\nTeks isi.\n", encoding="utf-8")
    result["scaffold"][preset] = len(bib_pages(Document(str(quick("none", preset)[0]))))
print(json.dumps(result))
'''


def test_sitaka_word_uses_the_drafts_own_bibliography_including_arabic(tmp_path: Path) -> None:
    runner = _docx_runner_cmd()
    if runner is None:
        pytest.skip("Neither python-docx/lxml nor uv is available in this test environment")
    driver = tmp_path / "driver.py"
    driver.write_text(WORD_BIB_DRIVER, encoding="utf-8")
    res = subprocess.run(
        [*runner, str(driver), str(DOCX_SCRIPT), str(tmp_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert res.returncode == 0, res.stdout + res.stderr
    result = json.loads(res.stdout.strip().splitlines()[-1])
    assert all(result["heading"].values()), result["heading"]
    assert not any(result["not_heading"].values()), result["not_heading"]
    assert {key: val for key, val in result["own"].items() if val != [0, [], 0, 1, True]} == {}
    assert result["scaffold"] and 1 in result["scaffold"].values(), "book presets still add the page to a draft without one"


EXTRACT_SCRIPTS = REPO_ROOT / "skills" / "sitaka-extract" / "scripts"
PPTX_FIXTURE = """# /// script
# requires-python = ">=3.10"
# dependencies = ["python-pptx"]
# ///
import sys
from pptx import Presentation
deck = Presentation()
for title in ("Pendahuluan", "قال الشافعي في الرسالة"):
    slide = deck.slides.add_slide(deck.slide_layouts[1])
    slide.shapes.title.text = title
    slide.placeholders[1].text = f"Isi {title}"
deck.save(sys.argv[1])
"""
EPUB_FILES = {
    "mimetype": "application/epub+zip",
    "META-INF/container.xml": '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>'
    '<rootfile full-path="book.opf" media-type="application/oebps-package+xml"/></rootfiles></container>',
    "book.opf": '<package xmlns="http://www.idpf.org/2007/opf" xmlns:dc="http://purl.org/dc/elements/1.1/">'
    "<metadata><dc:title>Kitab</dc:title></metadata>"
    '<manifest><item id="a" href="a.xhtml" media-type="application/xhtml+xml"/></manifest>'
    '<spine><itemref idref="a"/></spine></package>',
    "a.xhtml": "<html><body><h1>باب العلم</h1><p>Isi bab pertama buku ini.</p></body></html>",
}


def _uv_script(script: Path, *args: object) -> subprocess.CompletedProcess[str]:
    if shutil.which("uv") is None:
        pytest.skip("uv is required to run PEP 723 scripts")
    res = subprocess.run(
        ["uv", "run", "--script", str(script), *map(str, args)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    assert res.returncode == 0, res.stdout + res.stderr
    return res


def test_extract_reads_pptx_epub_html_and_verifies_quotes(tmp_path: Path) -> None:
    paper = tmp_path / "paper"
    paper.mkdir()
    fixture = tmp_path / "make_pptx.py"
    fixture.write_text(PPTX_FIXTURE, encoding="utf-8")
    _uv_script(fixture, paper / "slides.pptx")
    with zipfile.ZipFile(paper / "book.epub", "w") as zf:
        for name, content in EPUB_FILES.items():
            zf.writestr(name, content)
    (paper / "page.html").write_text("<html><body><h1>العلم</h1><p>Isi laman.</p></body></html>", encoding="utf-8")
    (paper / "fake.pptx").write_bytes(b"bukan pptx")
    with zipfile.ZipFile(paper / "wrong.pptx", "w") as zf:
        zf.writestr("note.txt", "zip biasa")
    with zipfile.ZipFile(paper / "bomb.epub", "w") as zf:
        for idx in range(2001):
            zf.writestr(f"f{idx}", "")
    (paper / "main.pdf.html").write_text("<html><body>Please log in</body></html>", encoding="utf-8")
    (paper / "audio.mp3").write_bytes(b"x")
    (paper / "rusak.xlsx").write_bytes(b"bukan xlsx")
    (paper / "rusak.zip").write_bytes(b"bukan zip")
    with zipfile.ZipFile(paper / "luar.zip", "w") as zf:
        zf.writestr("dalam.zip", b"")

    _uv_script(EXTRACT_SCRIPTS / "process_paper.py", "--paper_dir", paper)

    processed = paper / "processed"
    manifest = json.loads((processed / "paper_manifest.json").read_text(encoding="utf-8"))
    assert {Path(e["file_path"]).name for e in manifest["supplements"]} == {"slides.pptx", "book.epub", "page.html"}
    skipped = {Path(e["file_path"]).name: e["skip_reason"] for e in manifest["skipped"]}
    assert set(skipped) == {
        "fake.pptx", "wrong.pptx", "bomb.epub", "main.pdf.html", "audio.mp3", "rusak.xlsx", "rusak.zip", "dalam.zip",
    }  # fmt: skip
    assert "maximum file count" in skipped["bomb.epub"] and "unsupported" in skipped["audio.mp3"]
    assert "# باب العلم" in (processed / "book.epub.parsed.txt").read_text(encoding="utf-8")
    assert "# العلم" in (processed / "page.html.parsed.txt").read_text(encoding="utf-8")

    quotes = [
        ("slides.pptx", "قال الشافعي في الرسالة"),
        ("book.epub", "Isi bab pertama buku ini."),
        ("page.html", "Isi laman."),
        ("slides.pptx", "kutipan yang tidak pernah ada"),
    ]
    records = [
        {"paper_id": "p", "n": n, "provenance": {"file_path": name, "target_text": quote}}
        for n, (name, quote) in enumerate(quotes)
    ]
    (tmp_path / "in.json").write_text(json.dumps(records), encoding="utf-8")
    out = tmp_path / "out.json"
    _uv_script(EXTRACT_SCRIPTS / "verify_provenance.py", "-i", tmp_path / "in.json", "-o", out, "-p", paper)
    verified = {rec["n"]: rec["provenance"] for rec in json.loads(out.read_text(encoding="utf-8"))}
    assert set(verified) == {0, 1, 2}
    assert verified[0]["page_number"] == 2
