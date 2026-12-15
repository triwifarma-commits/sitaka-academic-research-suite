"""Comprehensive unit tests for sitaka_research.cli."""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

import pytest
from rich.console import Console

import sitaka_research
from sitaka_research import cli, mcp_server
from sitaka_research.models import PaperRecord, ProviderSearchResult


def _bind_consoles(monkeypatch: pytest.MonkeyPatch) -> tuple[io.StringIO, io.StringIO]:
    out_buf = io.StringIO()
    err_buf = io.StringIO()
    monkeypatch.setattr(cli, "console", Console(file=out_buf, force_terminal=False, color_system=None, width=160))
    monkeypatch.setattr(cli, "err_console", Console(file=err_buf, force_terminal=False, color_system=None, width=160))
    return out_buf, err_buf


def test_cli_version_flag(capsys: pytest.CaptureFixture[str]) -> None:
    for flag in ("--version", "-V"):
        with pytest.raises(SystemExit) as exc_info:
            cli.main([flag])
        assert exc_info.value.code == 0
        out = capsys.readouterr().out.strip()
        assert out == f"sitaka-research {sitaka_research.__version__}"


def test_list_providers_human_and_json_parity_with_mcp(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    out_buf, _ = _bind_consoles(monkeypatch)
    assert cli.main(["list-providers"]) == 0
    table_text = out_buf.getvalue()
    assert "25 Providers" in table_text
    assert "openalex" in table_text
    assert "opencitations" in table_text

    assert cli.main(["list-providers", "--json"]) == 0
    cli_payload = json.loads(capsys.readouterr().out)
    mcp_resp = mcp_server.handle_jsonrpc_message(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "list_providers", "arguments": {}}}
    )
    assert mcp_resp is not None
    mcp_payload = mcp_resp["result"]["structuredContent"]
    assert cli_payload == mcp_payload
    assert cli_payload["total"] == 25


def test_doctor_json_matches_mcp_payload_exactly(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["doctor", "--json"]) == 0
    cli_payload = json.loads(capsys.readouterr().out)
    mcp_payload = mcp_server._doctor_payload()
    assert cli_payload == mcp_payload
    assert cli_payload["total_providers"] == 25
    assert cli_payload["server_version"] == sitaka_research.__version__
    assert set(cli_payload["tools"]) == {"uv", "uvx", "git", "npx"}
    assert "supp_ai" in cli_payload


def test_doctor_human_escapes_bracketed_paths_and_lists_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    out_buf, _ = _bind_consoles(monkeypatch)
    fake_payload = {
        "env_path": r"D:\workspace\scholar\[research]\.env",
        "ready_count": 18,
        "total_providers": 25,
        "ready_providers": ["openalex"],
        "needs_email": [{"id": "crossref", "env_vars": ["CROSSREF_EMAIL"]}],
        "needs_api_key": [{"id": "scopus", "env_vars": ["SCOPUS_API_KEY"], "signup_url": "https://dev.elsevier.com/"}],
        "modes": {
            "SITAKA_TIER_MODE": "balanced",
            "CROSSREF_MODE": "auto",
            "SEMANTIC_SCHOLAR_MODE": "auto",
            "SPRINGER_API_MODE": "meta",
            "CORE_API_ENDPOINT": "works",
            "WOS_API_MODE": "expanded",
        },
        "tools": {"uv": True, "uvx": False, "git": True, "npx": False},
        "supp_ai": {"mode": "misconfigured", "data_dir": r"C:\[bad]\supp", "error": "Missing [meta.json]"},
        "server_version": sitaka_research.__version__,
        "python_version": "3.12.0",
    }
    monkeypatch.setattr(cli, "collect_doctor_status", lambda: fake_payload)

    rc = cli.main(["doctor"])
    assert rc == 0
    rendered = out_buf.getvalue()
    assert r"D:\workspace\scholar\[research]\.env" in rendered
    assert "READY: 18/25" in rendered
    assert "uv=OK | uvx=MISSING | git=OK | npx=MISSING" in rendered
    assert "misconfigured" in rendered
    assert "Missing [meta.json]" in rendered
    assert "Crossref (CROSSREF_EMAIL)" in rendered
    assert "Scopus (Elsevier) (SCOPUS_API_KEY) -> https://dev.elsevier.com/" in rendered


def test_setup_forwards_flags_and_supports_cli_and_headless_fallback(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from sitaka_research import setup_cli

    _, err_buf = _bind_consoles(monkeypatch)
    captured_argv: list[list[str]] = []

    def fake_setup_cli_main(argv: list[str] | None = None) -> int:
        captured_argv.append(list(argv or []))
        return 0

    monkeypatch.setattr(setup_cli, "main", fake_setup_cli_main)
    env_file = tmp_path / ".env"

    # Non-interactive flags always route to setup_cli in-process.
    rc = cli.main(
        [
            "setup",
            "--check",
            "--reconfigure",
            "--sync-env",
            "--env",
            str(env_file),
            "--platforms",
            "cursor",
            "windsurf",
            "--stage",
            "4",
            "--mcp",
            "sitaka-mcp",
            "hal-mcp",
        ]
    )
    assert rc == 0
    assert len(captured_argv) == 1
    cmd = captured_argv[0]
    assert "--check" in cmd
    assert "--reconfigure" in cmd
    assert "--sync-env" in cmd
    assert "--env" in cmd and str(env_file) in cmd
    assert "--platforms" in cmd and "cursor" in cmd and "windsurf" in cmd
    assert "--stage" in cmd and "4" in cmd
    assert "--mcp" in cmd and "sitaka-mcp" in cmd and "hal-mcp" in cmd

    # --cli forces terminal setup_cli even on desktop; headless auto-falls back to CLI.
    monkeypatch.setattr(cli, "_can_launch_desktop_gui", lambda: True)
    assert cli.main(["setup", "--cli", "--reconfigure"]) == 0
    assert captured_argv[-1] == ["--reconfigure"]

    monkeypatch.setattr(cli, "_can_launch_desktop_gui", lambda: False)
    assert cli.main(["setup", "--env", str(env_file)]) == 0
    assert captured_argv[-1] == ["--env", str(env_file)]
    assert err_buf.getvalue() == ""


def test_setup_gui_default_desktop_and_flag_validation(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from sitaka_research import setup_cli, setup_gui

    _, err_buf = _bind_consoles(monkeypatch)
    calls: list[dict[str, object]] = []

    def fake_run_standalone(**kwargs: object) -> int:
        calls.append(kwargs)
        return 0

    monkeypatch.setattr(setup_gui, "run_standalone_wizard", fake_run_standalone)

    env_file = tmp_path / ".env"

    # On a desktop session, `sitaka-research setup` defaults to GUI mode.
    monkeypatch.setattr(cli, "_can_launch_desktop_gui", lambda: True)
    assert cli.main(["setup", "--env", str(env_file)]) == 0
    assert calls[-1] == {
        "env_path": env_file,
        "stage": None,
        "platforms": [],
        "mcps": None,
        "open_browser": True,
    }

    # --gui and --window work even in headless environments when explicitly requested.
    monkeypatch.setattr(cli, "_can_launch_desktop_gui", lambda: False)
    rc = cli.main(
        [
            "setup",
            "--gui",
            "--no-browser",
            "--env",
            str(env_file),
            "--stage",
            "4",
            "--platforms",
            "claude",
            "antigravity",
            "--mcp",
            "sitaka-mcp",
        ]
    )
    assert rc == 0
    assert calls[-1] == {
        "env_path": env_file,
        "stage": 4,
        "platforms": ["claude", "antigravity"],
        "mcps": ["sitaka-mcp"],
        "open_browser": False,
    }

    assert cli.main(["setup", "--window"]) == 0
    assert calls[-1]["open_browser"] is True

    # Fail-fast on invalid flag combinations.
    assert cli.main(["setup", "--gui", "--cli"]) == 1
    assert cli.main(["setup", "--cli", "--no-browser"]) == 1
    assert cli.main(["setup", "--no-browser"]) == 1  # headless without --gui
    assert "--no-browser" in err_buf.getvalue()

    for bad_flag in ("--check", "--sync-env", "--dry-run"):
        assert cli.main(["setup", "--gui", bad_flag]) == 1

    assert cli.main(["setup", "--gui", "--stage", "5"]) == 0
    assert calls[-1]["stage"] == 5
    assert cli.main(["setup", "--cli", "--stage", "5"]) == 1

    # Direct setup_cli.main --gui delegates to setup_gui.run_standalone_wizard.
    assert setup_cli.main(["--gui", "--no-browser", "--env", str(env_file), "--stage", "2", "--platforms", "cursor"]) == 0
    assert calls[-1] == {
        "env_path": env_file,
        "stage": 2,
        "platforms": ["cursor"],
        "mcps": None,
        "open_browser": False,
    }
    assert setup_cli.main(["--no-browser"]) == 1
    assert setup_cli.main(["--gui", "--check"]) == 1


def test_search_human_output_surfaces_errors_blocked_skipped_and_escapes_markup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    out_buf, err_buf = _bind_consoles(monkeypatch)

    async def fake_search_all(query: str, limit_per_provider: int = 5, provider_ids=None, tier_mode=None):
        return (
            [
                PaperRecord(
                    title="Safe [Bracketed] Paper",
                    provider="openalex",
                    sources=["openalex", "crossref"],
                    year=2025,
                    doi="10.1000/test.1",
                    is_retracted=True,
                )
            ],
            [
                ProviderSearchResult(provider_id="openalex", status="ok", papers=[], elapsed_ms=10.0),
                ProviderSearchResult(provider_id="crossref", status="error", message="HTTP [500] upstream error"),
                ProviderSearchResult(provider_id="dblp", status="blocked", message="HTTP [202] anti-bot"),
                ProviderSearchResult(provider_id="scopus", status="skipped_missing_key", message="Missing key"),
            ],
        )

    monkeypatch.setattr(cli, "search_all", fake_search_all)
    rc = cli.main(["search", "[bold]rag[/bold]"])
    assert rc == 0
    rendered = out_buf.getvalue()
    assert "[bold]rag[/bold]" in rendered
    assert "[openalex+crossref] (2025) Safe [Bracketed] Paper | DOI: 10.1000/test.1 [RETRACTED]" in rendered
    assert "[ERROR] crossref: HTTP [500] upstream error" in rendered
    assert "[BLOCKED] dblp: HTTP [202] anti-bot" in rendered
    assert "1 provider(s) skipped" in rendered
    assert err_buf.getvalue() == ""


def test_search_json_and_compact(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    async def fake_search_all(query: str, limit_per_provider: int = 5, provider_ids=None, tier_mode=None):
        assert query == "rag"
        assert limit_per_provider == 3
        assert provider_ids == ["openalex", "arxiv"]
        assert tier_mode == "free"
        return (
            [PaperRecord(title="Compact Test", provider="openalex", year=2024, doi="10.1000/c.1")],
            [ProviderSearchResult(provider_id="openalex", status="ok", papers=[], elapsed_ms=5.2)],
        )

    monkeypatch.setattr(cli, "search_all", fake_search_all)
    rc = cli.main(["search", "  rag  ", "--limit", "3", "--providers", "openalex", "arxiv", "--tier", "free", "--json", "--compact"])
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    assert data["query"] == "rag"
    assert data["total_unique"] == 1
    assert data["papers"][0]["doi"] == "10.1000/c.1"
    assert "publisher" not in data["papers"][0]


@pytest.mark.parametrize(
    ("argv", "expected_fragment"),
    [
        (["search", "   "], "non-empty"),
        (["search", "rag", "--limit", "0"], "--limit must be between 1 and 50"),
        (["search", "rag", "--limit", "51"], "--limit must be between 1 and 50"),
        (["search", "rag", "--providers", "openalex", "bogus_id"], "Unknown provider ID(s): bogus_id"),
    ],
)
def test_search_fail_fast_validation_human_and_json(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    argv: list[str],
    expected_fragment: str,
) -> None:
    _, err_buf = _bind_consoles(monkeypatch)
    called = False

    async def should_not_run(*args: Any, **kwargs: Any):
        nonlocal called
        called = True
        return [], []

    monkeypatch.setattr(cli, "search_all", should_not_run)

    # Human mode -> stderr + exit 1, no literal Rich tags.
    assert cli.main(argv) == 1
    assert not called
    err_text = err_buf.getvalue()
    assert expected_fragment in err_text
    assert "[red]" not in err_text

    # JSON mode -> stdout {"error": ...} + exit 1.
    assert cli.main([*argv, "--json"]) == 1
    assert not called
    payload = json.loads(capsys.readouterr().out)
    assert expected_fragment in payload["error"]


def test_search_runtime_exception_handled_cleanly(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _, err_buf = _bind_consoles(monkeypatch)

    async def exploding_search(*args: Any, **kwargs: Any):
        raise RuntimeError("socket [reset]")

    monkeypatch.setattr(cli, "search_all", exploding_search)

    assert cli.main(["search", "rag"]) == 1
    assert "socket [reset]" in err_buf.getvalue()
    assert "[red]" not in err_buf.getvalue()

    assert cli.main(["search", "rag", "--json"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["error"] == "socket [reset]"


@pytest.mark.parametrize(
    ("argv", "expected_fragment"),
    [
        (["supp-ai", "   "], "Agent must be a non-empty string"),
        (["supp-ai", "ginkgo", "--with", "  "], "--with must be a non-empty string"),
        (["supp-ai", "ginkgo", "--limit", "0"], "--limit must be between 1 and 50"),
        (["supp-ai", "ginkgo", "--limit", "51"], "--limit must be between 1 and 50"),
        (["supp-ai", "ginkgo", "--with", "warfarin", "--search-only"], "--search-only cannot be combined with --with"),
    ],
)
def test_supp_ai_fail_fast_validation_and_no_markup_leak(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    argv: list[str],
    expected_fragment: str,
) -> None:
    _, err_buf = _bind_consoles(monkeypatch)
    called = False

    async def should_not_run(*args: Any, **kwargs: Any):
        nonlocal called
        called = True
        return {}

    monkeypatch.setattr(cli, "query_supp_ai", should_not_run)
    monkeypatch.setattr(cli, "search_supp_ai_agents", should_not_run)

    assert cli.main(argv) == 1
    assert not called
    err_text = err_buf.getvalue()
    assert expected_fragment in err_text
    assert "[red]" not in err_text
    assert "[/red]" not in err_text

    assert cli.main([*argv, "--json"]) == 1
    assert not called
    payload = json.loads(capsys.readouterr().out)
    assert expected_fragment in payload["error"]


def test_supp_ai_payload_error_and_exception_no_markup_leak(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _, err_buf = _bind_consoles(monkeypatch)

    async def error_payload(*args: Any, **kwargs: Any):
        return {"error": "No agent matching [unknown]"}

    monkeypatch.setattr(cli, "query_supp_ai", error_payload)
    assert cli.main(["supp-ai", "unknown"]) == 1
    err_text = err_buf.getvalue()
    assert "No agent matching [unknown]" in err_text
    assert "[yellow]" not in err_text
    assert "[/yellow]" not in err_text

    assert cli.main(["supp-ai", "unknown", "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["error"] == "No agent matching [unknown]"

    async def exploding_supp(*args: Any, **kwargs: Any):
        raise RuntimeError("db [corrupt]")

    monkeypatch.setattr(cli, "query_supp_ai", exploding_supp)
    assert cli.main(["supp-ai", "ginkgo"]) == 1
    assert "db [corrupt]" in err_buf.getvalue()
    assert "[red]" not in err_buf.getvalue()


def test_supp_ai_human_empty_search_and_no_pair_evidence(monkeypatch: pytest.MonkeyPatch) -> None:
    out_buf, _ = _bind_consoles(monkeypatch)

    async def fake_search_empty(*args: Any, **kwargs: Any):
        return {"mode": "live_api", "total": 0, "matches": []}

    async def fake_pair_empty(*args: Any, **kwargs: Any):
        return {
            "mode": "live_api",
            "agent_a": {"preferred_name": "Ginkgo", "cui": "C3531686"},
            "agent_b": {"preferred_name": "Aspirin", "cui": "C0004057"},
            "interaction_id": None,
            "evidence": [],
        }

    monkeypatch.setattr(cli, "search_supp_ai_agents", fake_search_empty)
    monkeypatch.setattr(cli, "query_supp_ai", fake_pair_empty)

    assert cli.main(["supp-ai", "nonexistent", "--search-only"]) == 0
    assert "No matching agents found." in out_buf.getvalue()

    assert cli.main(["supp-ai", "ginkgo", "--with", "aspirin"]) == 0
    assert "No documented interaction evidence found for this pair." in out_buf.getvalue()


def test_verify_doi_and_resolve_human_and_validation(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    out_buf, err_buf = _bind_consoles(monkeypatch)

    # Blank input fails fast without calling resolver.
    assert cli.main(["verify-doi", "   "]) == 1
    assert "DOI must be a non-empty string." in err_buf.getvalue()
    assert cli.main(["resolve", "   ", "--json"]) == 1
    assert "Identifier must be a non-empty string." in json.loads(capsys.readouterr().out)["error"]

    async def fake_verify(doi: str, **kwargs: Any):
        return {
            "status": "VERIFIED",
            "canonical_doi": "10.1038/nature12373",
            "paper": {"title": "Thermometry", "authors": ["G. Kucsko"], "year": 2013, "venue": "Nature"},
            "integrity": {"oa_pdf_url": "https://oa.example.edu/paper.pdf"},
            "mismatch_report": {"checked": True, "has_mismatch": False, "discrepancies": []},
            "citations": {"apa7": "Kucsko, G. (2013). Thermometry. Nature."},
        }

    async def fake_resolve(identifier: str, **kwargs: Any):
        return {
            "found": True,
            "id_type": "arxiv",
            "canonical_id": "1706.03762",
            "paper": {
                "title": "Attention Is All You Need",
                "authors": ["A. Vaswani"],
                "year": 2017,
                "pdf_url": "https://arxiv.org/pdf/1706.03762.pdf",
            },
            "citations": {"apa7": "Vaswani, A. (2017). Attention Is All You Need."},
        }

    monkeypatch.setattr(cli, "verify_doi", fake_verify)
    monkeypatch.setattr(cli, "resolve_identifier", fake_resolve)

    assert cli.main(["verify-doi", "10.1038/nature12373"]) == 0
    assert cli.main(["resolve", "arXiv:1706.03762"]) == 0
    rendered = out_buf.getvalue()
    assert "[VERIFIED] 10.1038/nature12373" in rendered
    assert "OA PDF: https://oa.example.edu/paper.pdf" in rendered
    assert "[FOUND] arxiv: 1706.03762" in rendered
    assert "Attention Is All You Need" in rendered


def test_mcp_dispatch_utf8_config_and_keyboard_interrupt(monkeypatch: pytest.MonkeyPatch) -> None:
    called = False

    def fake_mcp() -> int:
        nonlocal called
        called = True
        return 0

    monkeypatch.setattr(cli, "run_mcp_stdio_server", fake_mcp)
    assert cli.main(["mcp"]) == 0
    assert called

    # Non-reconfigurable streams should not crash _configure_utf8_streams().
    monkeypatch.setattr(cli.sys, "stdout", io.StringIO())
    monkeypatch.setattr(cli.sys, "stderr", io.StringIO())
    cli._configure_utf8_streams()

    def raise_interrupt(*args: Any, **kwargs: Any) -> int:
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "cmd_doctor", raise_interrupt)
    assert cli.main(["doctor"]) == 130


def test_emit_error_and_search_error_summary_redact_secrets(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    out_buf, err_buf = _bind_consoles(monkeypatch)
    secret_msg = (
        "HTTPStatusError: 401 for https://api.ieee.org/search"
        "?q=ai&apikey=ieee_cli_secret_555&mailto=scholar@univ.edu"
    )

    assert cli._emit_error(secret_msg, as_json=True) == 1
    payload = json.loads(capsys.readouterr().out)
    assert "ieee_cli_secret_555" not in payload["error"]
    assert "scholar@univ.edu" not in payload["error"]
    assert "apikey=***" in payload["error"]
    assert "mailto=***" in payload["error"]

    assert cli._emit_error(secret_msg, as_json=False) == 1
    err_text = err_buf.getvalue()
    assert "ieee_cli_secret_555" not in err_text
    assert "scholar@univ.edu" not in err_text
    assert "apikey=***" in err_text
    assert "mailto=***" in err_text

    async def fake_search_all(query: str, limit_per_provider: int = 5, provider_ids=None, tier_mode=None):
        return (
            [],
            [
                ProviderSearchResult(
                    provider_id="springer_nature",
                    status="error",
                    message="HTTPStatusError: 401 at https://api.springernature.com/meta/v2/json?api_key=cli_row_secret_321",
                )
            ],
        )

    monkeypatch.setattr(cli, "search_all", fake_search_all)
    assert cli.main(["search", "rag"]) == 0
    rendered = out_buf.getvalue()
    assert "cli_row_secret_321" not in rendered
    assert "api_key=***" in rendered
