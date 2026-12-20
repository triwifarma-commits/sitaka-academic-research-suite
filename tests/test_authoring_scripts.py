"""Tests for Sitaka authoring & publishing scripts (sitaka_metrics.py & sitaka_word.py)."""

from __future__ import annotations

import importlib.util
import py_compile
import shutil
import subprocess
import sys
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
    unpacked = process_paper._unpack_archives(str(big_zip.parent), str(unpack_root))
    assert unpacked == []
    assert "Skipping unsafe zip archive" in capsys.readouterr().out
