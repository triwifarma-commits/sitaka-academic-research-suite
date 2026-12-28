"""Unit tests for the 4-stage setup wizard, safe MCP merge, env sync, and 3-state live ping."""

from __future__ import annotations

import io
import json
import os
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.parse
from pathlib import Path

import pytest

from sitaka_research import setup_cli as setup_wizard
from sitaka_research import setup_core


def test_safe_merge_mcp_config_handles_zero_byte_and_creates_backup(tmp_path: Path) -> None:
    cfg = tmp_path / "mcp_config.json"
    cfg.write_bytes(b"")

    out_path, bak_path = setup_wizard.safe_merge_mcp_config(
        cfg,
        {"arxiv-mcp-server": {"command": "uvx", "args": ["arxiv-mcp-server"]}},
    )
    assert out_path == cfg
    assert bak_path is not None
    assert bak_path.parent == cfg.parent
    assert bak_path.name.startswith("mcp_config.json.bak.")
    assert bak_path.read_bytes() == b""

    merged = json.loads(cfg.read_text(encoding="utf-8"))
    assert merged == {
        "mcpServers": {
            "arxiv-mcp-server": {"command": "uvx", "args": ["arxiv-mcp-server"]},
        }
    }


def test_safe_merge_mcp_config_preserves_non_mcp_keys_and_existing_servers(tmp_path: Path) -> None:
    cfg = tmp_path / "mcp_config.json"
    original = {
        "theme": "dark",
        "projects": {"demo": True},
        "mcpServers": {
            "existing-server": {"command": "node", "args": ["index.js"]},
        },
    }
    cfg.write_text(json.dumps(original), encoding="utf-8")

    _, bak_path = setup_wizard.safe_merge_mcp_config(
        cfg,
        {"serpapi-mcp": {"serverUrl": "https://mcp.serpapi.com/key123/mcp"}},
    )
    assert bak_path is not None
    assert json.loads(bak_path.read_text(encoding="utf-8")) == original

    merged = json.loads(cfg.read_text(encoding="utf-8"))
    assert merged["theme"] == "dark"
    assert merged["projects"] == {"demo": True}
    assert "existing-server" in merged["mcpServers"]
    assert merged["mcpServers"]["serpapi-mcp"]["serverUrl"] == "https://mcp.serpapi.com/key123/mcp"


def test_safe_merge_mcp_config_rejects_corrupt_json(tmp_path: Path) -> None:
    cfg = tmp_path / "mcp_config.json"
    cfg.write_text("{corrupt json", encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        setup_wizard.safe_merge_mcp_config(cfg, {"a": {"command": "echo"}})
    assert cfg.read_text(encoding="utf-8") == "{corrupt json"


def test_sync_env_template_preserves_old_and_adds_new(tmp_path: Path) -> None:
    example = tmp_path / ".env.example"
    example.write_text(
        "OPENALEX_EMAIL=your_email@example.com\nNCBI_EMAIL=your_email@example.com\nSPRINGER_API_MODE=meta\n",
        encoding="utf-8",
    )
    env_file = tmp_path / ".env"
    env_file.write_text(
        "OPENALEX_EMAIL=keepme@univ.edu\nSCOPUS_API_KEY=real_scopus_key\n",
        encoding="utf-8",
    )

    lines = setup_wizard.sync_env_template(env_file, example_path=example)
    text = env_file.read_text(encoding="utf-8")
    assert "OPENALEX_EMAIL=keepme@univ.edu" in text
    assert "SCOPUS_API_KEY=real_scopus_key" in text
    assert "NCBI_EMAIL=your_email@example.com" in text
    assert "SPRINGER_API_MODE=meta" in text
    assert setup_wizard.get_line_env_value(lines, "OPENALEX_EMAIL") == "keepme@univ.edu"


def test_set_env_var_quotes_spaces_and_hash() -> None:
    lines = ["FOO=bar"]
    lines = setup_wizard.set_env_var(lines, "FOO", "pass word #1")
    assert lines == ['FOO="pass word #1"']
    assert setup_wizard.get_line_env_value(lines, "FOO") == "pass word #1"


def test_live_test_key_three_states(monkeypatch) -> None:
    # 1. NCBI HTTP 400 with "API key invalid" -> invalid
    def mock_ncbi_invalid(req, timeout=10):
        raise urllib.error.HTTPError(
            req.full_url,
            400,
            "Bad Request",
            hdrs=None,
            fp=io.BytesIO(b'{"ERROR":"API key invalid"}'),
        )

    monkeypatch.setattr(urllib.request, "urlopen", mock_ncbi_invalid)
    status, msg = setup_wizard.live_test_key("NCBI_API_KEY", "bad_ncbi_key")
    assert status == "invalid"
    assert "API key invalid" in msg

    # 2. Zenodo /api/user/records HTTP 403 -> invalid
    seen_urls: list[str] = []

    def mock_zenodo_403(req, timeout=10):
        seen_urls.append(req.full_url)
        raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", hdrs=None, fp=io.BytesIO(b""))

    monkeypatch.setattr(urllib.request, "urlopen", mock_zenodo_403)
    status, _ = setup_wizard.live_test_key("ZENODO_ACCESS_TOKEN", "bad_zenodo_tok")
    assert seen_urls == ["https://zenodo.org/api/user/records?size=1"]
    assert status == "invalid"

    # 3. Network / SSL error on NASA_ADS_API_KEY -> unverified (never valid!)
    def mock_ssl_error(req, timeout=10):
        raise urllib.error.URLError(ssl.SSLError("certificate verify failed"))

    monkeypatch.setattr(urllib.request, "urlopen", mock_ssl_error)
    status, _ = setup_wizard.live_test_key("NASA_ADS_API_KEY", "some_key")
    assert status == "unverified"

    # 4. HTTP 200 -> valid
    class DummyResp:
        status = 200

        def read(self):
            return b'{"ok": true}'

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=10: DummyResp())
    status, _ = setup_wizard.live_test_key("SEMANTIC_SCHOLAR_API_KEY", "valid_s2_key")
    assert status == "valid"


def test_stage4_filters_placeholder_env_vars(tmp_path: Path, monkeypatch) -> None:
    captured: dict[str, dict] = {}

    def fake_safe_merge(cfg_path: Path, new_servers: dict[str, dict]):
        captured.update(new_servers)
        return cfg_path, None

    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(setup_wizard, "safe_merge_mcp_config", fake_safe_merge)
    monkeypatch.setattr(setup_wizard, "_print_mcp_prereq_status", lambda: (True, True))

    inputs = iter(["3", "1"])  # [3] paper-search-mcp, [1] Antigravity
    monkeypatch.setattr("builtins.input", lambda _: next(inputs))

    lines = [
        "SEMANTIC_SCHOLAR_API_KEY=your_semantic_scholar_api_key_here",
        "CORE_API_KEY=your_core_api_key_here",
        "IEEE_API_KEY=real_ieee_key_123",
    ]
    setup_wizard.run_stage_4_mcp(lines, default_platforms=[])
    assert "paper-search-mcp" in captured
    assert captured["paper-search-mcp"]["env"] == {"IEEE_API_KEY": "real_ieee_key_123"}


def test_configure_hermes_mcp_uses_valid_cli_flags_and_falls_back_when_not_saved(monkeypatch, capsys) -> None:
    calls: list[list[str]] = []

    class Res:
        def __init__(self, rc: int = 0, stdout: str = ""):
            self.returncode = rc
            self.stdout = stdout

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        if cmd[1:4] == ["mcp", "list", "--json"]:
            return Res(0, "[]")  # e.g. interactive add was cancelled
        return Res(0, "")

    monkeypatch.setattr(setup_wizard.shutil, "which", lambda name: "/usr/bin/hermes" if name == "hermes" else None)
    monkeypatch.setattr(setup_wizard.subprocess, "run", fake_run)

    servers = {
        "arxiv-mcp-server": {
            "command": "uvx",
            "args": ["arxiv-mcp-server", "--storage-path", "/tmp/arxiv"],
        },
        "serpapi-mcp": {
            "serverUrl": "https://mcp.serpapi.com/testkey/mcp",
        },
    }
    setup_wizard._configure_hermes_mcp(servers, "testkey")

    stdio_cmd = calls[0]
    assert "--arg" not in stdio_cmd
    assert "--args" in stdio_cmd
    assert stdio_cmd[stdio_cmd.index("--args") + 1 :] == ["arxiv-mcp-server", "--storage-path", "/tmp/arxiv"]

    http_cmd = calls[1]
    assert "--transport" not in http_cmd
    assert "--header" not in http_cmd
    assert "--url" in http_cmd and "--auth" in http_cmd

    out = capsys.readouterr().out
    assert "[Hermes Fallback]" in out
    assert "arxiv-mcp-server:" in out
    assert "serpapi-mcp:" in out
    assert "${SERPAPI_API_KEY}" in out
    assert "testkey" not in out


def test_configure_claude_and_codex_fallback_on_oserror(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(setup_wizard.shutil, "which", lambda name: f"C:\\fake\\{name}.ps1")

    def raise_oserror(*args, **kwargs):
        raise OSError(193, "%1 is not a valid Win32 application")

    monkeypatch.setattr(setup_wizard.subprocess, "run", raise_oserror)

    servers = {"arxiv-mcp-server": {"command": "uvx", "args": ["arxiv-mcp-server", "--storage-path", "/tmp/a"]}}
    setup_wizard._configure_claude_mcp(servers, "")
    claude_data = json.loads((tmp_path / ".claude.json").read_text(encoding="utf-8"))
    assert "arxiv-mcp-server" in claude_data["mcpServers"]

    setup_wizard._configure_codex_mcp(servers, "")
    out = capsys.readouterr().out
    assert "[Codex Fallback]" in out


def test_stage1_backfills_missing_email_vars_on_enter(tmp_path: Path, monkeypatch) -> None:
    assert "OPENALEX_EMAIL" not in setup_wizard.SHARED_EMAIL_VARS
    env_file = tmp_path / ".env"
    lines = [
        "CROSSREF_EMAIL=scholar@univ.edu",
        "UNPAYWALL_EMAIL=scholar@univ.edu",
        "NCBI_EMAIL=your_email@example.com",
    ]
    monkeypatch.setattr("builtins.input", lambda _: "")
    updated = setup_wizard.run_stage_1_email(lines, env_file, reconfigure=False)
    assert setup_wizard.get_line_env_value(updated, "NCBI_EMAIL") == "scholar@univ.edu"


def test_install_pubmed_mcp_raises_on_pip_failure_and_skips_venv_server_py(tmp_path: Path, monkeypatch) -> None:
    install_dir = tmp_path / "pubmed-mcp"
    (install_dir / ".git").mkdir(parents=True)
    (install_dir / "requirements.txt").write_text("mcp\n", encoding="utf-8")
    venv_py = install_dir / ".venv" / ("Scripts/python.exe" if setup_wizard.os.name == "nt" else "bin/python")
    venv_py.parent.mkdir(parents=True)
    venv_py.write_text("", encoding="utf-8")
    fake_site_server = install_dir / ".venv" / "Lib" / "site-packages" / "server.py"
    fake_site_server.parent.mkdir(parents=True)
    fake_site_server.write_text("# wrong", encoding="utf-8")

    class Res:
        def __init__(self, rc: int, stdout: str = ""):
            self.returncode = rc
            self.stdout = stdout

    monkeypatch.setattr(
        setup_wizard.subprocess,
        "run",
        lambda cmd, **kw: (
            Res(1)
            if "pip" in cmd
            else Res(0, stdout=setup_core.PUBMED_MCP_COMMIT if "rev-parse" in cmd else "")
        ),
    )
    with pytest.raises(RuntimeError, match="pip install"):
        setup_wizard.install_pubmed_mcp(install_dir)

    monkeypatch.setattr(
        setup_wizard.subprocess,
        "run",
        lambda cmd, **kw: Res(0, stdout=setup_core.PUBMED_MCP_COMMIT if "rev-parse" in cmd else ""),
    )
    with pytest.raises(FileNotFoundError, match="server.py"):
        setup_wizard.install_pubmed_mcp(install_dir)

    # Mismatched git HEAD commit must fail closed before venv/pip runs
    monkeypatch.setattr(
        setup_wizard.subprocess,
        "run",
        lambda cmd, **kw: Res(0, stdout="deadbeef" * 5 if "rev-parse" in cmd else ""),
    )
    with pytest.raises(RuntimeError, match="commit verification failed"):
        setup_wizard.install_pubmed_mcp(install_dir)


def test_mcp_pin_and_retry_paste_new_key(tmp_path: Path, monkeypatch) -> None:
    payloads = setup_wizard._build_mcp_payloads(
        selected_mcps=["paper-search-mcp"],
        env_map={},
        pubmed_paths=None,
        arxiv_storage=tmp_path,
    )
    assert payloads["paper-search-mcp"]["args"] == ["--with", "mcp<2", "paper-search-mcp==0.1.4"]

    # Simulate: first paste returns unverified, then user pastes a replacement key at [r/s/Enter]
    calls: list[str] = []

    def fake_live(var: str, val: str):
        calls.append(val)
        if val == "bad_or_unverified_1":
            return "unverified", "SSL error"
        return "valid", "VALID (HTTP 200)"

    monkeypatch.setattr(setup_wizard, "live_test_key", fake_live)
    inputs = iter(["bad_or_unverified_1", "good_replacement_key_123"])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs))

    lines = ["NASA_ADS_API_KEY=your_nasa_ads_api_key_here"]
    updated = setup_wizard._prompt_single_credential(
        lines=lines,
        var="NASA_ADS_API_KEY",
        title="NASA ADS",
        tier="free_key",
        default_signup_url="https://scixplorer.org",
        reconfigure=False,
    )
    assert calls == ["bad_or_unverified_1", "good_replacement_key_123"]
    assert setup_wizard.get_line_env_value(updated, "NASA_ADS_API_KEY") == "good_replacement_key_123"


def test_stage3_openalex_mode_choice_and_openalex_mcp(tmp_path: Path, monkeypatch, capsys) -> None:
    env_file = tmp_path / ".env"
    monkeypatch.setattr(setup_wizard, "live_test_key", lambda var, val: ("valid", "VALID (HTTP 200)"))

    # Pick [2] Free API Key for OpenAlex, enter key, skip remaining Stage 3 prompts
    inputs_free_key = iter(["2", "oa_free_key_123", "", "", "", "", "", "", "", ""])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs_free_key))
    updated = setup_wizard.run_stage_3_branches_and_upgrades(["OPENALEX_API_KEY="], env_file, reconfigure=False)
    assert setup_wizard.get_line_env_value(updated, "OPENALEX_API_KEY") == "oa_free_key_123"

    # Pick [1] Anonymous clears existing OpenAlex key
    inputs_anon = iter(["1", "", "", "", "", "", "", "", ""])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs_anon))
    cleared = setup_wizard.run_stage_3_branches_and_upgrades(updated, env_file, reconfigure=False)
    assert setup_wizard.get_line_env_value(cleared, "OPENALEX_API_KEY") == ""

    # Verify openalex-mcp payload and host configurators
    payloads = setup_wizard._build_mcp_payloads(
        selected_mcps=["openalex-mcp"],
        env_map={},
        pubmed_paths=None,
        arxiv_storage=tmp_path,
    )
    assert payloads["openalex-mcp"] == {"serverUrl": "https://mcp.openalex.org/mcp"}

    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(setup_wizard.shutil, "which", lambda name: None)
    setup_wizard._configure_hermes_mcp(payloads, "")
    setup_wizard._configure_claude_mcp(payloads, "")
    setup_wizard._configure_codex_mcp(payloads, "")
    out = capsys.readouterr().out
    assert "openalex-mcp:" in out
    assert "https://mcp.openalex.org/mcp" in out
    claude_data = json.loads((tmp_path / ".claude.json").read_text(encoding="utf-8"))
    assert claude_data["mcpServers"]["openalex-mcp"] == {"type": "http", "url": "https://mcp.openalex.org/mcp"}


def test_stage3_crossref_polite_plus_and_fallback(tmp_path: Path, monkeypatch) -> None:
    env_file = tmp_path / ".env"
    monkeypatch.setattr(setup_wizard, "live_test_key", lambda var, val: ("valid", "VALID (HTTP 200)"))

    # Pick [1] Polite Pool
    inputs_polite = iter(["", "1", "", "", "", "", "", "", ""])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs_polite))
    lines_polite = setup_wizard.run_stage_3_branches_and_upgrades(["CROSSREF_MODE=auto"], env_file, reconfigure=False)
    assert setup_wizard.get_line_env_value(lines_polite, "CROSSREF_MODE") == "polite"

    # Pick [2] Metadata Plus but skip entering key -> safe fallback to 'auto'
    inputs_plus_skip = iter(["", "2", "", "", "", "", "", "", "", ""])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs_plus_skip))
    lines_fallback = setup_wizard.run_stage_3_branches_and_upgrades(
        ["CROSSREF_MODE=polite", "CROSSREF_PLUS_API_KEY="], env_file, reconfigure=False
    )
    assert setup_wizard.get_line_env_value(lines_fallback, "CROSSREF_MODE") == "auto"

    # Pick [2] Metadata Plus and provide valid key -> saves key and sets CROSSREF_MODE=plus
    inputs_plus_ok = iter(["", "2", "cr_plus_key_999", "", "", "", "", "", "", ""])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs_plus_ok))
    lines_plus = setup_wizard.run_stage_3_branches_and_upgrades(
        ["CROSSREF_MODE=auto", "CROSSREF_PLUS_API_KEY="], env_file, reconfigure=False
    )
    assert setup_wizard.get_line_env_value(lines_plus, "CROSSREF_PLUS_API_KEY") == "cr_plus_key_999"
    assert setup_wizard.get_line_env_value(lines_plus, "CROSSREF_MODE") == "plus"


def test_doaj_api_key_live_test_and_ready_without_key(monkeypatch) -> None:
    import io
    import urllib.error

    monkeypatch.delenv("DOAJ_API_KEY", raising=False)
    doaj_row = next(r for r in setup_wizard.list_provider_statuses() if r["id"] == "doaj")
    assert doaj_row["status"] == "READY"

    def fake_401(*args, **kwargs):
        raise urllib.error.HTTPError("https://doaj.org", 401, "Unauthorized", {}, io.BytesIO(b""))

    monkeypatch.setattr(setup_wizard.urllib.request, "urlopen", fake_401)
    st_bad, _ = setup_wizard.live_test_key("DOAJ_API_KEY", "bad_doaj_key")
    assert st_bad == "invalid"

    class OkResp:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b"{}"

    monkeypatch.setattr(setup_wizard.urllib.request, "urlopen", lambda *a, **kw: OkResp())
    st_ok, _ = setup_wizard.live_test_key("DOAJ_API_KEY", "good_doaj_key")
    assert st_ok == "valid"


def test_stage3_openaire_modes_and_live_tests(tmp_path: Path, monkeypatch) -> None:
    import io
    import urllib.error

    def fake_err(code: int):
        def _raiser(*args, **kwargs):
            raise urllib.error.HTTPError("https://api.openaire.eu", code, "Err", {}, io.BytesIO(b""))
        return _raiser

    monkeypatch.setattr(setup_wizard.urllib.request, "urlopen", fake_err(403))
    st_acc, _ = setup_wizard.live_test_key("OPENAIRE_ACCESS_TOKEN", "bad_acc")
    assert st_acc == "invalid"

    monkeypatch.setattr(setup_wizard.urllib.request, "urlopen", fake_err(400))
    st_ref, _ = setup_wizard.live_test_key("OPENAIRE_REFRESH_TOKEN", "bad_ref")
    assert st_ref == "invalid"

    monkeypatch.setattr(setup_wizard, "live_test_key", lambda var, val: ("valid", "VALID (HTTP 200)"))
    env_file = tmp_path / ".env"
    inputs = iter(["", "", "", "", "3", "oa_refresh_tok_abc", "", "", "", ""])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs))
    updated = setup_wizard.run_stage_3_branches_and_upgrades(["OPENAIRE_REFRESH_TOKEN="], env_file, reconfigure=False)
    assert setup_wizard.get_line_env_value(updated, "OPENAIRE_REFRESH_TOKEN") == "oa_refresh_tok_abc"


def test_stage4_hal_mcp_and_zenodo_live_timeout(tmp_path: Path, monkeypatch, capsys) -> None:
    payloads = setup_wizard._build_mcp_payloads(
        selected_mcps=["hal-mcp"],
        env_map={},
        pubmed_paths=None,
        arxiv_storage=tmp_path,
    )
    assert payloads["hal-mcp"] == {"serverUrl": "https://api.archives-ouvertes.fr/mcp"}

    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(setup_wizard.shutil, "which", lambda name: None)
    setup_wizard._configure_hermes_mcp(payloads, "")
    setup_wizard._configure_claude_mcp(payloads, "")
    setup_wizard._configure_codex_mcp(payloads, "")
    out = capsys.readouterr().out
    assert "hal-mcp:" in out
    assert "https://api.archives-ouvertes.fr/mcp" in out
    claude_data = json.loads((tmp_path / ".claude.json").read_text(encoding="utf-8"))
    assert claude_data["mcpServers"]["hal-mcp"] == {
        "type": "http",
        "url": "https://api.archives-ouvertes.fr/mcp",
    }

    seen_timeouts: list[float] = []

    class DummyResp:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b"{}"

    def fake_urlopen(req, timeout=10):
        seen_timeouts.append(timeout)
        return DummyResp()

    monkeypatch.setattr(setup_wizard.urllib.request, "urlopen", fake_urlopen)
    st, _ = setup_wizard.live_test_key("ZENODO_ACCESS_TOKEN", "zen_valid_tok")
    assert st == "valid"
    assert seen_timeouts == [20]


def test_stage3_semantic_scholar_key_mode_prompts_and_falls_back(tmp_path: Path, monkeypatch) -> None:
    env_file = tmp_path / ".env"
    monkeypatch.setattr(setup_wizard, "live_test_key", lambda var, val: ("valid", "VALID (HTTP 200)"))

    # Pick [3] key when SEMANTIC_SCHOLAR_API_KEY is empty and skip entering key -> safe fallback to 'auto'
    inputs_skip = iter(["", "", "3", "", "", "", "", "", "", ""])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs_skip))
    lines_fallback = setup_wizard.run_stage_3_branches_and_upgrades(
        ["SEMANTIC_SCHOLAR_MODE=auto", "SEMANTIC_SCHOLAR_API_KEY="], env_file, reconfigure=False
    )
    assert setup_wizard.get_line_env_value(lines_fallback, "SEMANTIC_SCHOLAR_MODE") == "auto"

    # Pick [3] key and provide valid key -> saves key and sets SEMANTIC_SCHOLAR_MODE=key
    inputs_ok = iter(["", "", "3", "s2_key_valid_123", "", "", "", "", "", ""])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs_ok))
    lines_key = setup_wizard.run_stage_3_branches_and_upgrades(
        ["SEMANTIC_SCHOLAR_MODE=auto", "SEMANTIC_SCHOLAR_API_KEY="], env_file, reconfigure=False
    )
    assert setup_wizard.get_line_env_value(lines_key, "SEMANTIC_SCHOLAR_API_KEY") == "s2_key_valid_123"
    assert setup_wizard.get_line_env_value(lines_key, "SEMANTIC_SCHOLAR_MODE") == "key"


def test_stage4_scix_mcp_payload_maps_nasa_ads_api_key(tmp_path: Path) -> None:
    payloads = setup_wizard._build_mcp_payloads(
        selected_mcps=["scix-mcp"],
        env_map={"NASA_ADS_API_KEY": "ads_real_token_123"},
        pubmed_paths=None,
        arxiv_storage=tmp_path,
    )
    assert payloads["scix-mcp"] == {
        "command": "npx",
        "args": ["-y", "scix-mcp@1.1.0"],
        "env": {"SCIX_API_TOKEN": "ads_real_token_123"},
    }

    payloads_placeholder = setup_wizard._build_mcp_payloads(
        selected_mcps=["scix-mcp"],
        env_map={"NASA_ADS_API_KEY": "your_nasa_ads_api_key_here"},
        pubmed_paths=None,
        arxiv_storage=tmp_path,
    )
    assert payloads_placeholder["scix-mcp"]["env"]["SCIX_API_TOKEN"] == "${NASA_ADS_API_KEY}"


def test_stage3_springer_api_mode_allows_openaccess_and_meta(tmp_path: Path, monkeypatch) -> None:
    env_file = tmp_path / ".env"
    # Stage 3 prompts: openalex, crossref, s2, springer_mode, core, openaire, 4 optional upgrades
    inputs_oa = iter(["", "", "", "2", "", "", "", "", "", ""])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs_oa))
    lines_oa = setup_wizard.run_stage_3_branches_and_upgrades(
        ["SPRINGER_API_KEY=sp_key_123", "SPRINGER_API_MODE=meta"], env_file, reconfigure=False
    )
    assert setup_wizard.get_line_env_value(lines_oa, "SPRINGER_API_MODE") == "openaccess"

    inputs_meta = iter(["", "", "", "1", "", "", "", "", "", ""])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs_meta))
    lines_meta = setup_wizard.run_stage_3_branches_and_upgrades(lines_oa, env_file, reconfigure=False)
    assert setup_wizard.get_line_env_value(lines_meta, "SPRINGER_API_MODE") == "meta"


def test_wos_live_test_key_starter_fallback_and_stage3_mode(tmp_path: Path, monkeypatch) -> None:
    seen_urls: list[str] = []

    class StarterResp:
        status = 200

        def read(self):
            return b'{"hits": []}'

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_urlopen(req, timeout=10):
        seen_urls.append(req.full_url)
        if "/api/wos?" in req.full_url:
            raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", hdrs=None, fp=io.BytesIO(b""))
        return StarterResp()

    monkeypatch.setattr(setup_wizard.urllib.request, "urlopen", fake_urlopen)
    status, msg = setup_wizard.live_test_key("WOS_API_KEY", "wos_starter_key_123")
    assert status == "valid"
    assert "Starter" in msg
    assert any("/api/wos?" in u for u in seen_urls)
    assert any("/apis/wos-starter/v1/documents" in u for u in seen_urls)

    env_file = tmp_path / ".env"
    # Stage 3 prompts: openalex, crossref, s2, core, wos_mode, openaire, 4 optional upgrades
    inputs_starter = iter(["", "", "", "", "2", "", "", "", "", ""])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs_starter))
    lines = setup_wizard.run_stage_3_branches_and_upgrades(
        ["WOS_API_KEY=wos_starter_key_123", "WOS_API_MODE=expanded"], env_file, reconfigure=False
    )
    assert setup_wizard.get_line_env_value(lines, "WOS_API_MODE") == "starter"


def test_stage4_run_passes_nasa_ads_key_to_scix_mcp(tmp_path: Path, monkeypatch) -> None:
    captured: dict[str, dict] = {}
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(
        setup_wizard,
        "safe_merge_mcp_config",
        lambda cfg_path, new_servers: (captured.update(new_servers) or (cfg_path, None)),
    )
    inputs = iter(["7", "1"])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs))
    setup_wizard.run_stage_4_mcp(["NASA_ADS_API_KEY=ads_real_token_999"], default_platforms=[])
    assert captured["scix-mcp"]["env"]["SCIX_API_TOKEN"] == "ads_real_token_999"


def test_stage4_sitaka_mcp_payload_and_menu_selection(tmp_path: Path, monkeypatch) -> None:
    captured: dict[str, dict] = {}
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(
        setup_wizard,
        "safe_merge_mcp_config",
        lambda cfg_path, new_servers: (captured.update(new_servers) or (cfg_path, None)),
    )
    inputs = iter(["8", "1"])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs))
    setup_wizard.run_stage_4_mcp([], default_platforms=[])
    assert captured["sitaka-mcp"] == {
        "command": setup_wizard.sys.executable,
        "args": ["-m", "sitaka_research.cli", "mcp"],
    }


def test_stage4_new_hosts_atomic_merge_schemas(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    sample_servers = {
        "sitaka-mcp": {
            "command": "/usr/bin/python3",
            "args": ["-m", "sitaka_research.cli", "mcp"],
            "env": {"SITAKA_TIER_MODE": "balanced"},
        },
        "hal-mcp": {"serverUrl": "https://api.archives-ouvertes.fr/mcp"},
        "serpapi-mcp": {"serverUrl": "https://mcp.serpapi.com/serp_key_123/mcp"},
    }

    setup_wizard._configure_cursor_mcp(sample_servers, "serp_key_123")
    cursor_cfg = json.loads((tmp_path / ".cursor" / "mcp.json").read_text(encoding="utf-8"))
    assert cursor_cfg["mcpServers"]["hal-mcp"] == {"url": "https://api.archives-ouvertes.fr/mcp"}
    assert cursor_cfg["mcpServers"]["serpapi-mcp"] == {
        "url": "https://mcp.serpapi.com/mcp",
        "headers": {"Authorization": "Bearer serp_key_123"},
    }

    setup_wizard._configure_windsurf_mcp(sample_servers, "serp_key_123")
    windsurf_cfg = json.loads((tmp_path / ".codeium" / "windsurf" / "mcp_config.json").read_text(encoding="utf-8"))
    assert windsurf_cfg["mcpServers"]["hal-mcp"] == {"serverUrl": "https://api.archives-ouvertes.fr/mcp"}
    assert windsurf_cfg["mcpServers"]["serpapi-mcp"]["serverUrl"] == "https://mcp.serpapi.com/mcp"
    assert windsurf_cfg["mcpServers"]["serpapi-mcp"]["headers"]["Authorization"] == "Bearer serp_key_123"

    setup_wizard._configure_gemini_cli_mcp(sample_servers, "serp_key_123")
    gemini_cfg = json.loads((tmp_path / ".gemini" / "settings.json").read_text(encoding="utf-8"))
    assert gemini_cfg["mcpServers"]["hal-mcp"] == {"httpUrl": "https://api.archives-ouvertes.fr/mcp"}
    assert gemini_cfg["mcpServers"]["serpapi-mcp"]["httpUrl"] == "https://mcp.serpapi.com/mcp"

    setup_wizard._configure_opencode_mcp(sample_servers, "serp_key_123")
    opencode_cfg = json.loads((tmp_path / ".config" / "opencode" / "opencode.json").read_text(encoding="utf-8"))
    assert opencode_cfg["mcp"]["sitaka-mcp"] == {
        "type": "local",
        "command": ["/usr/bin/python3", "-m", "sitaka_research.cli", "mcp"],
        "enabled": True,
        "environment": {"SITAKA_TIER_MODE": "balanced"},
    }
    assert opencode_cfg["mcp"]["hal-mcp"] == {
        "type": "remote",
        "url": "https://api.archives-ouvertes.fr/mcp",
        "enabled": True,
    }
    assert opencode_cfg["mcp"]["serpapi-mcp"]["headers"]["Authorization"] == "Bearer serp_key_123"

    setup_wizard._configure_copilot_mcp(sample_servers, "serp_key_123")
    copilot_cfg = json.loads((tmp_path / ".copilot" / "mcp-config.json").read_text(encoding="utf-8"))
    assert copilot_cfg["mcpServers"]["sitaka-mcp"] == {
        "type": "stdio",
        "command": "/usr/bin/python3",
        "args": ["-m", "sitaka_research.cli", "mcp"],
        "env": {"SITAKA_TIER_MODE": "balanced"},
    }
    assert copilot_cfg["mcpServers"]["hal-mcp"] == {
        "type": "http",
        "url": "https://api.archives-ouvertes.fr/mcp",
    }
    assert copilot_cfg["mcpServers"]["serpapi-mcp"]["headers"]["Authorization"] == "Bearer serp_key_123"


def test_set_env_var_deduplicates_and_save_env_lines_is_atomic(tmp_path: Path) -> None:
    lines = ["FOO=old1", "BAR=keep", "FOO=old2"]
    updated = setup_wizard.set_env_var(lines, "FOO", "newval")
    assert updated == ["FOO=newval", "BAR=keep"]

    env_file = tmp_path / ".env"
    setup_wizard.save_env_lines(env_file, updated)
    assert env_file.read_text(encoding="utf-8") == "FOO=newval\nBAR=keep\n"
    # No leftover temporary files
    assert [p.name for p in tmp_path.iterdir()] == [".env"]


def test_live_test_key_redacts_secrets_and_tests_opencitations(monkeypatch) -> None:
    def raise_url_err(req, timeout=10):
        raise RuntimeError(f"Connection failed for {req.full_url}")

    monkeypatch.setattr(setup_wizard.urllib.request, "urlopen", raise_url_err)
    status, msg = setup_wizard.live_test_key("SERPAPI_API_KEY", "super_secret_token_987")
    assert status == "unverified"
    assert "super_secret_token_987" not in msg
    assert "***" in msg

    class OkResp:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b"[]"

    seen_headers: dict[str, str] = {}

    def ok_oc(req, timeout=10):
        seen_headers.update(dict(req.header_items()))
        return OkResp()

    monkeypatch.setattr(setup_wizard.urllib.request, "urlopen", ok_oc)
    st_ok, _ = setup_wizard.live_test_key("OPENCITATIONS_ACCESS_TOKEN", "oc_valid_tok_123")
    assert st_ok == "valid"
    assert any(k.lower() == "authorization" and v == "oc_valid_tok_123" for k, v in seen_headers.items())

    def fail_oc(req, timeout=10):
        raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", hdrs=None, fp=io.BytesIO(b""))

    monkeypatch.setattr(setup_wizard.urllib.request, "urlopen", fail_oc)
    st_bad, _ = setup_wizard.live_test_key("OPENCITATIONS_ACCESS_TOKEN", "oc_bad_tok")
    assert st_bad == "invalid"


def test_stage3_scopus_insttoken_and_opencitations_prompts(tmp_path: Path, monkeypatch) -> None:
    env_file = tmp_path / ".env"
    monkeypatch.setattr(setup_wizard, "live_test_key", lambda var, val: ("valid", "VALID (HTTP 200)"))
    # Stage 3 prompts: openalex, crossref, s2, core, scopus_insttoken, openaire, 4 optional upgrades (last=opencitations)
    inputs = iter(["", "", "", "", "inst_tok_abc", "", "", "", "", "oc_tok_xyz"])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs))
    updated = setup_wizard.run_stage_3_branches_and_upgrades(
        ["SCOPUS_API_KEY=scopus_real_key_123", "SCOPUS_INSTTOKEN=", "OPENCITATIONS_ACCESS_TOKEN="],
        env_file,
        reconfigure=False,
    )
    assert setup_wizard.get_line_env_value(updated, "SCOPUS_INSTTOKEN") == "inst_tok_abc"
    assert setup_wizard.get_line_env_value(updated, "OPENCITATIONS_ACCESS_TOKEN") == "oc_tok_xyz"


def test_stage4_per_host_error_isolation_and_non_interactive_stage_flag(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(setup_wizard, "REPO_ROOT", tmp_path)
    (tmp_path / ".env.example").write_text("SITAKA_TIER_MODE=balanced\n", encoding="utf-8")
    env_file = tmp_path / ".env"

    # Corrupt Cursor MCP config must not prevent Gemini CLI MCP merge
    cursor_cfg = tmp_path / ".cursor" / "mcp.json"
    cursor_cfg.parent.mkdir(parents=True, exist_ok=True)
    cursor_cfg.write_text("{corrupt json", encoding="utf-8")

    rc = setup_wizard.main(
        ["--stage", "4", "--mcp", "sitaka-mcp", "hal-mcp", "--platforms", "cursor", "gemini", "--env", str(env_file)]
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert "[ERROR] Failed to configure MCP for 'cursor'" in out

    gemini_cfg = json.loads((tmp_path / ".gemini" / "settings.json").read_text(encoding="utf-8"))
    assert "sitaka-mcp" in gemini_cfg["mcpServers"]
    assert gemini_cfg["mcpServers"]["hal-mcp"] == {"httpUrl": "https://api.archives-ouvertes.fr/mcp"}


def test_codex_fallback_redacts_secrets(monkeypatch, capsys) -> None:
    monkeypatch.setattr(setup_wizard.shutil, "which", lambda name: None)
    servers = {
        "serpapi-mcp": {"serverUrl": "https://mcp.serpapi.com/secret_serp/mcp"},
        "paper-search-mcp": {"command": "uvx", "args": ["paper-search-mcp"], "env": {"CORE_API_KEY": "secret_core"}},
    }
    setup_wizard._configure_codex_mcp(servers, "secret_serp")
    out = capsys.readouterr().out
    assert "[Codex Fallback]" in out
    assert "${SERPAPI_API_KEY}" in out
    assert "${CORE_API_KEY}" in out
    assert "secret_serp" not in out
    assert "secret_core" not in out


def test_main_handles_keyboard_interrupt_and_eof_gracefully(tmp_path: Path, monkeypatch, capsys) -> None:
    env_file = tmp_path / ".env"

    def raise_kb(*args, **kwargs):
        raise KeyboardInterrupt()

    monkeypatch.setattr(setup_wizard, "run_interactive", raise_kb)
    assert setup_wizard.main(["--env", str(env_file)]) == 130
    assert "[INTERRUPTED]" in capsys.readouterr().out

    def raise_eof(*args, **kwargs):
        raise EOFError()

    monkeypatch.setattr(setup_wizard, "run_interactive", raise_eof)
    assert setup_wizard.main(["--env", str(env_file)]) == 0
    assert "[EOF]" in capsys.readouterr().out


def test_provider_categories_and_status_table_access_models(capsys) -> None:
    assert not hasattr(setup_wizard, "PACKAGE_COMMERCIAL_PROVIDERS")
    groups = setup_wizard.summarize_provider_categories()
    assert len(groups["free_no_key"]) == 18
    assert len(groups["free_personal_key"]) == 1
    assert len(groups["freemium_key"]) == 4
    assert len(groups["institutional_email_key"]) == 1
    assert len(groups["paid_only"]) == 1
    assert len(groups["with_paid_branches"]) == 8

    setup_wizard.print_status_table()
    out = capsys.readouterr().out
    assert "Access Model" in out
    assert "Freemium +Paid" in out
    assert "Paid Only" in out
    assert "Inst. Email +Paid" in out
    assert "Breakdown: Free (No Key)=18 | Free Key=1 | Freemium=4 | Inst. Email=1 | Paid Only=1 | With Paid Branches=8" in out


def test_stage2_recommendations_paid_branches_and_custom_tier_mode(tmp_path: Path, monkeypatch, capsys) -> None:
    env_file = tmp_path / ".env"

    # [5] Full Paid prints all 5 category recommendations and paid-branch Stage 3 guidance
    inputs_paid = iter(["5", "", "", "", "", "", "", "", ""])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs_paid))
    lines_paid = setup_wizard.run_stage_2_packages([], env_file, reconfigure=False)
    out_paid = capsys.readouterr().out
    assert setup_wizard.get_line_env_value(lines_paid, "SITAKA_TIER_MODE") == "full"
    assert "Free Personal Key" in out_paid
    assert "Freemium" in out_paid
    assert "Institutional" in out_paid
    assert "Paid Only" in out_paid
    assert "[PAID BRANCHES]" in out_paid
    assert "Crossref Metadata Plus" in out_paid
    assert "SCOPUS_INSTTOKEN" in out_paid

    # [6] Custom selecting Web of Science (#8) -> auto-sets SITAKA_TIER_MODE=full
    inputs_custom_paid = iter(["6", "8", ""])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs_custom_paid))
    lines_custom_paid = setup_wizard.run_stage_2_packages([], env_file, reconfigure=False)
    assert setup_wizard.get_line_env_value(lines_custom_paid, "SITAKA_TIER_MODE") == "full"

    # [6] Custom selecting NASA ADS (#2) -> keeps SITAKA_TIER_MODE=balanced
    inputs_custom_free_key = iter(["6", "2", ""])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs_custom_free_key))
    lines_custom_free_key = setup_wizard.run_stage_2_packages([], env_file, reconfigure=False)
    assert setup_wizard.get_line_env_value(lines_custom_free_key, "SITAKA_TIER_MODE") == "balanced"


def test_shamela_mcp_selection_and_payload(tmp_path: Path) -> None:
    assert setup_wizard._parse_mcp_selection(["shamela-mcp"]) == ["shamela-mcp"]
    assert setup_wizard._parse_mcp_selection(["shamela"]) == ["shamela-mcp"]
    assert setup_wizard._parse_mcp_selection(["9"]) == ["shamela-mcp"]
    all_ids = setup_wizard._parse_mcp_selection(["all"])
    assert "shamela-mcp" in all_ids
    assert len(all_ids) == 10
    assert setup_wizard._parse_mcp_selection(["11"]) == all_ids
    for token in ("10", "mendeley", "mendeley-mcp"):
        assert setup_wizard._parse_mcp_selection([token]) == ["mendeley-mcp"]

    payloads = setup_wizard._build_mcp_payloads(["shamela-mcp"], {}, None, tmp_path)
    assert payloads == {"shamela-mcp": {"serverUrl": "https://mcp.shamela.ws"}}


def test_resolve_sitaka_python_prefers_venv_and_falls_back(tmp_path: Path) -> None:
    import sys

    # No .venv -> falls back to sys.executable
    assert setup_wizard._resolve_sitaka_python(repo_root=tmp_path) == sys.executable

    # With .venv -> resolves to .venv python
    venv_py = (
        tmp_path / ".venv" / "Scripts" / "python.exe"
        if setup_wizard.os.name == "nt"
        else tmp_path / ".venv" / "bin" / "python"
    )
    venv_py.parent.mkdir(parents=True)
    venv_py.write_text("", encoding="utf-8")
    assert setup_wizard._resolve_sitaka_python(repo_root=tmp_path) == str(venv_py.resolve())


def test_build_mcp_payloads_template_driven_omits_empty_env_and_has_fallback(tmp_path: Path) -> None:
    pubmed_paths = (tmp_path / "py", tmp_path / "server.py")
    payloads = setup_wizard._build_mcp_payloads(
        selected_mcps=["pubmed-mcp", "paper-search-mcp", "arxiv-mcp-server", "sitaka-mcp"],
        env_map={},
        pubmed_paths=pubmed_paths,
        arxiv_storage=tmp_path / "arxiv",
    )
    assert "env" not in payloads["pubmed-mcp"]
    assert "env" not in payloads["paper-search-mcp"]
    assert payloads["pubmed-mcp"]["command"] == str(pubmed_paths[0])
    assert payloads["arxiv-mcp-server"]["args"][-1] == str(tmp_path / "arxiv")

    # Missing mcp/ directory falls back cleanly without error
    fallback_payloads = setup_wizard._build_mcp_payloads(
        selected_mcps=["hal-mcp", "shamela-mcp", "paper-search-mcp"],
        env_map={"CORE_API_KEY": "real_core_key"},
        pubmed_paths=None,
        arxiv_storage=tmp_path / "arxiv",
        mcp_dir=tmp_path / "nonexistent_mcp_dir",
    )
    assert fallback_payloads["hal-mcp"]["serverUrl"] == "https://api.archives-ouvertes.fr/mcp"
    assert fallback_payloads["shamela-mcp"]["serverUrl"] == "https://mcp.shamela.ws"
    assert fallback_payloads["paper-search-mcp"]["env"] == {"CORE_API_KEY": "real_core_key"}


def test_stage4_dry_run_is_non_mutating_and_masks_secrets(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(setup_wizard, "_print_mcp_prereq_status", lambda: (True, True))

    def fail_if_called(*args, **kwargs):
        raise AssertionError("Mutating helper should not be called during --dry-run")

    monkeypatch.setattr(setup_wizard, "install_pubmed_mcp", fail_if_called)
    monkeypatch.setattr(setup_wizard, "safe_merge_mcp_config", fail_if_called)
    monkeypatch.setattr(setup_wizard, "_configure_claude_mcp", fail_if_called)

    lines = [
        "SERPAPI_API_KEY=super_secret_serp_9876",
        "NASA_ADS_API_KEY=super_secret_ads_5432",
    ]
    setup_wizard.run_stage_4_mcp(
        lines,
        default_platforms=["antigravity", "claude"],
        selected_mcp_ids=["pubmed-mcp", "arxiv-mcp-server", "serpapi-mcp", "scix-mcp", "sitaka-mcp"],
        dry_run=True,
    )
    out = capsys.readouterr().out
    assert "[DRY-RUN]" in out
    assert "super_secret_serp_9876" not in out
    assert "super_secret_ads_5432" not in out
    assert "****9876" in out
    assert "****5432" in out
    assert not (tmp_path / ".sitaka").exists()
    assert not (tmp_path / ".gemini").exists()
    assert not (tmp_path / ".claude.json").exists()


def test_cli_setup_forwards_dry_run(monkeypatch) -> None:
    from sitaka_research import cli, setup_cli

    seen_cmds: list[list[str]] = []

    monkeypatch.setattr(setup_cli, "main", lambda argv=None: (seen_cmds.append(list(argv or [])), 0)[1])
    rc = cli.main(["setup", "--stage", "4", "--mcp", "sitaka-mcp", "--platforms", "antigravity", "--dry-run"])
    assert rc == 0
    assert seen_cmds and "--dry-run" in seen_cmds[0]


def test_sanitize_error_text_redacts_slashes_spaces_encodings_and_query_params() -> None:
    secret = "sec ret/tok+en"
    enc_full = urllib.parse.quote(secret, safe="")
    enc_slash = urllib.parse.quote(secret, safe="/")
    raw_msg = (
        f"raw={secret} full={enc_full} slash={enc_slash} "
        "url=https://example.org/search?api_key=key_one&apikey=key_two&refreshToken=tok_three&q=ai"
    )
    sanitized = setup_core._sanitize_error_text(raw_msg, secret)
    assert secret not in sanitized
    assert enc_full not in sanitized
    assert enc_slash not in sanitized
    assert "key_one" not in sanitized
    assert "key_two" not in sanitized
    assert "tok_three" not in sanitized
    assert "api_key=***" in sanitized
    assert "apikey=***" in sanitized
    assert "refreshToken=***" in sanitized
    assert "&q=ai" in sanitized
    assert setup_wizard._sanitize_error_text(raw_msg, secret) == sanitized


def test_install_pubmed_mcp_quiet_pipes_output_and_sanitizes_stderr(tmp_path: Path, monkeypatch) -> None:
    install_dir = tmp_path / "pubmed-mcp"
    (install_dir / ".git").mkdir(parents=True)
    (install_dir / "requirements.txt").write_text("mcp\n", encoding="utf-8")
    venv_py = install_dir / ".venv" / ("Scripts/python.exe" if setup_core.os.name == "nt" else "bin/python")
    venv_py.parent.mkdir(parents=True)
    venv_py.write_text("", encoding="utf-8")

    seen_kwargs: list[dict] = []

    class Res:
        def __init__(self, rc: int, stderr: str = "", stdout: str = ""):
            self.returncode = rc
            self.stderr = stderr
            self.stdout = stdout

    def fake_run(cmd, **kwargs):
        seen_kwargs.append(dict(kwargs))
        if "rev-parse" in cmd:
            return Res(0, stdout=setup_core.PUBMED_MCP_COMMIT)
        if "pip" in cmd:
            return Res(
                1,
                stderr=(
                    "\nline 1 noise\n"
                    "line 2 noise\n"
                    "line 3 detail\n\n"
                    "line 4 detail\n"
                    "ERROR: failed https://proxy.local/?api_key=leaky_pip_secret\n"
                ),
            )
        return Res(0)

    monkeypatch.setattr(setup_core.subprocess, "run", fake_run)
    with pytest.raises(RuntimeError) as exc_info:
        setup_core.install_pubmed_mcp(install_dir, quiet=True)

    assert seen_kwargs
    for kw in seen_kwargs:
        assert kw["check"] is False
        assert kw["stdout"] == subprocess.PIPE
        assert kw["stderr"] == subprocess.PIPE
        assert kw["text"] is True

    msg = str(exc_info.value)
    assert "pip install pubmed-mcp dependencies failed (exit 1)" in msg
    assert "line 1 noise" not in msg
    assert "line 2 noise" not in msg
    assert "line 3 detail" in msg
    assert "line 4 detail" in msg
    assert "leaky_pip_secret" not in msg
    assert "api_key=***" in msg


def test_preview_or_apply_stage4_mcp_invokes_install_pubmed_mcp_quiet(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(setup_core.shutil, "which", lambda name: "/usr/bin/git" if name == "git" else None)

    quiet_calls: list[dict] = []
    srv = tmp_path / "pubmed" / "server.py"
    py = tmp_path / "pubmed" / "python"

    def fake_install(target_dir=None, *, quiet: bool = False):
        quiet_calls.append({"target_dir": target_dir, "quiet": quiet})
        return py, srv

    monkeypatch.setattr(setup_core, "install_pubmed_mcp", fake_install)
    res = setup_core.preview_or_apply_stage4_mcp(
        ["pubmed-mcp"],
        ["antigravity"],
        dry_run=False,
        env_path=tmp_path / ".env",
    )
    assert res["ok"] is True
    assert quiet_calls == [{"target_dir": None, "quiet": True}]

    def failing_install(target_dir=None, *, quiet: bool = False):
        raise RuntimeError("clone failed for https://example.org/?token=secret_clone_tok")

    monkeypatch.setattr(setup_core, "install_pubmed_mcp", failing_install)
    res_err = setup_core.preview_or_apply_stage4_mcp(
        ["pubmed-mcp", "hal-mcp"],
        ["antigravity"],
        dry_run=False,
        env_path=tmp_path / ".env",
    )
    assert res_err["ok"] is True
    assert res_err["warnings"] == ["Failed to install pubmed-mcp: clone failed for https://example.org/?token=***"]


def test_save_env_updates_and_wizard_state_wos_database_id_and_nasa_ads_base_url(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(setup_core, "REPO_ROOT", tmp_path)
    for var in ("WOS_DATABASE_ID", "WOS_API_MODE", "NASA_ADS_BASE_URL"):
        monkeypatch.delenv(var, raising=False)

    env_file = tmp_path / ".env"

    # WOS_DATABASE_ID valid lowercase normalized to uppercase and displayed unmasked
    res = setup_core.save_env_updates({"WOS_DATABASE_ID": "medline"}, env_path=env_file)
    assert res["ok"] is True
    assert setup_core.get_line_env_value(env_file.read_text(encoding="utf-8").splitlines(), "WOS_DATABASE_ID") == "MEDLINE"
    state = res["state"]
    assert state["vars"]["WOS_DATABASE_ID"]["configured"] is True
    assert state["vars"]["WOS_DATABASE_ID"]["display"] == "MEDLINE"
    assert state["modes"]["WOS_DATABASE_ID"] == "MEDLINE"

    # WOS_DATABASE_ID rejects placeholders and invalid characters
    bad_placeholder = setup_core.save_env_updates({"WOS_DATABASE_ID": "your_wos_db_id"}, env_path=env_file)
    assert bad_placeholder["ok"] is False
    bad_chars = setup_core.save_env_updates({"WOS_DATABASE_ID": "bad id!"}, env_path=env_file)
    assert bad_chars["ok"] is False

    # WOS_DATABASE_ID empty resets to default (WOK for expanded, WOS for starter)
    reset_expanded = setup_core.save_env_updates({"WOS_DATABASE_ID": "", "WOS_API_MODE": "expanded"}, env_path=env_file)
    assert reset_expanded["ok"] is True
    assert reset_expanded["state"]["vars"]["WOS_DATABASE_ID"]["configured"] is False
    assert reset_expanded["state"]["vars"]["WOS_DATABASE_ID"]["display"] == ""
    assert reset_expanded["state"]["modes"]["WOS_DATABASE_ID"] == "WOK"

    reset_starter = setup_core.save_env_updates({"WOS_DATABASE_ID": "", "WOS_API_MODE": "starter"}, env_path=env_file)
    assert reset_starter["ok"] is True
    assert reset_starter["state"]["modes"]["WOS_DATABASE_ID"] == "WOS"

    # NASA_ADS_BASE_URL accepts aliases, https:// URLs, and empty string
    for val in ("scixplorer", "adsabs", "https://api.adsabs.harvard.edu/v1/search/query"):
        ok_ads = setup_core.save_env_updates({"NASA_ADS_BASE_URL": val}, env_path=env_file)
        assert ok_ads["ok"] is True
        assert ok_ads["state"]["vars"]["NASA_ADS_BASE_URL"]["configured"] is True
        assert ok_ads["state"]["vars"]["NASA_ADS_BASE_URL"]["display"] == val
        assert ok_ads["state"]["modes"]["NASA_ADS_BASE_URL"] == val

    reset_ads = setup_core.save_env_updates({"NASA_ADS_BASE_URL": ""}, env_path=env_file)
    assert reset_ads["ok"] is True
    assert reset_ads["state"]["vars"]["NASA_ADS_BASE_URL"]["configured"] is False
    assert reset_ads["state"]["modes"]["NASA_ADS_BASE_URL"] == "https://api.scixplorer.org/v1/search/query"

    # NASA_ADS_BASE_URL rejects http://, file://, and user:pass@
    for bad_url in (
        "http://api.scixplorer.org/v1/search/query",
        "file:///etc/passwd",
        "https://user:pass@api.scixplorer.org/v1/search/query",
    ):
        bad_ads = setup_core.save_env_updates({"NASA_ADS_BASE_URL": bad_url}, env_path=env_file)
        assert bad_ads["ok"] is False


def test_parse_platforms_normalizes_aliases_and_filters_invalid_hosts() -> None:
    assert setup_wizard._parse_platforms(["antigravity", "claude-code", "invalid_host"]) == [
        "antigravity",
        "claude",
    ]


def test_wizard_state_access_label_and_host_specific_dry_run_preview(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(setup_core.Path, "home", lambda: tmp_path)
    env_file = tmp_path / ".env"
    env_file.write_text("SERPAPI_API_KEY=serp_secret_abc123\n", encoding="utf-8")

    st = setup_core.get_wizard_state(env_file)
    springer = next(r for r in st["providers"] if r["id"] == "springer_nature")
    assert springer["access_model"] == "freemium_key"
    assert springer["access_label"] == "Freemium +Paid"

    prev = setup_core.preview_or_apply_stage4_mcp(
        ["sitaka-mcp", "serpapi-mcp"],
        ["antigravity", "opencode", "hermes"],
        dry_run=True,
        env_path=env_file,
    )
    assert prev["ok"] is True
    assert "mcpServers" in prev["preview"]["antigravity"]
    ag_serp = prev["preview"]["antigravity"]["mcpServers"]["serpapi-mcp"]
    assert ag_serp["serverUrl"] == "https://mcp.serpapi.com/mcp"
    assert "Authorization" in ag_serp["headers"]
    assert "mcp" in prev["preview"]["opencode"]
    assert prev["preview"]["opencode"]["mcp"]["sitaka-mcp"]["type"] == "local"
    assert prev["preview"]["hermes"]["mode"] == "manual_cli"
    assert "serp_secret_abc123" not in json.dumps(prev)
    assert not any("embeds SERPAPI_API_KEY in serverUrl" in w for w in prev["warnings"])

    built_tpl = setup_core._build_mcp_payloads(
        selected_mcps=["serpapi-mcp"],
        env_map={"SERPAPI_API_KEY": "serp_secret_abc123"},
        pubmed_paths=None,
        arxiv_storage=tmp_path / "arxiv",
    )
    assert built_tpl["serpapi-mcp"] == {
        "serverUrl": "https://mcp.serpapi.com/mcp",
        "headers": {"Authorization": "Bearer serp_secret_abc123"},
    }
    built_fb = setup_core._build_mcp_payloads(
        selected_mcps=["serpapi-mcp"],
        env_map={"SERPAPI_API_KEY": "serp_secret_abc123"},
        pubmed_paths=None,
        arxiv_storage=tmp_path / "arxiv",
        mcp_dir=tmp_path / "nonexistent_mcp_dir",
    )
    assert built_fb["serpapi-mcp"] == built_tpl["serpapi-mcp"]


def test_sec004_cli_hosts_never_receive_secrets_on_argv(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    monkeypatch.setattr(setup_core.Path, "home", lambda: tmp_path)
    invoked_cmds: list[list[str]] = []

    class Res:
        returncode = 0
        stdout = "[]"

    def fake_run(cmd, **kw):
        invoked_cmds.append(list(cmd))
        return Res()

    monkeypatch.setattr(setup_wizard.subprocess, "run", fake_run)
    monkeypatch.setattr(setup_wizard.shutil, "which", lambda name: f"/usr/bin/{name}")

    servers = {
        "hal-mcp": {"serverUrl": "https://api.archives-ouvertes.fr/mcp"},
        "scix-mcp": {"command": "npx", "args": ["-y", "scix-mcp@1.1.0"], "env": {"SCIX_API_TOKEN": "ads_secret_xyz"}},
        "serpapi-mcp": {"serverUrl": "https://mcp.serpapi.com/serp_secret_xyz/mcp"},
    }

    # Claude must bypass CLI entirely and merge atomically into ~/.claude.json when any secret exists
    setup_wizard._configure_claude_mcp(servers, "serp_secret_xyz")
    assert invoked_cmds == []
    assert (tmp_path / ".claude.json").is_file()

    # Hermes & Codex run CLI only for keyless entries (never putting ads_secret_xyz or serp_secret_xyz on argv)
    invoked_cmds.clear()
    setup_wizard._configure_hermes_mcp(servers, "serp_secret_xyz")
    setup_wizard._configure_codex_mcp(servers, "serp_secret_xyz")
    joined_argv = " ".join(" ".join(c) for c in invoked_cmds)
    assert "ads_secret_xyz" not in joined_argv
    assert "serp_secret_xyz" not in joined_argv
    assert any("scix-mcp" not in c for c in invoked_cmds)
    out = capsys.readouterr().out
    assert "${NASA_ADS_API_KEY}" in out or "${SCIX_API_TOKEN}" in out
    assert "ads_secret_xyz" not in out
    assert "serp_secret_xyz" not in out


def test_sec005_private_permissions_and_sec009_shortcut_quoting(tmp_path: Path, monkeypatch) -> None:
    chmod_calls: list[tuple[Path, int]] = []
    orig_chmod = setup_core.os.chmod
    monkeypatch.setattr(
        setup_core.os,
        "chmod",
        lambda p, mode: (chmod_calls.append((Path(p), mode)), orig_chmod(p, mode)),
    )

    env_file = tmp_path / ".env"
    example_file = tmp_path / ".env.example"
    example_file.write_text("CROSSREF_EMAIL=your_email@example.com\n", encoding="utf-8")
    setup_core.sync_env_template(env_file, example_path=example_file)
    assert env_file.is_file()

    cfg_file = tmp_path / "mcp.json"
    cfg_file.write_text('{"mcpServers": {}}\n', encoding="utf-8")
    _, bak_path = setup_core.safe_merge_mcp_config(cfg_file, {"hal-mcp": {"serverUrl": "https://api.archives-ouvertes.fr/mcp"}})
    assert bak_path is not None and bak_path.is_file()
    if setup_core.os.name != "nt":
        assert any(p == env_file and m == 0o600 for p, m in chmod_calls)
        assert any(p == bak_path and m == 0o600 for p, m in chmod_calls)

    # Test macOS & Linux desktop shortcut escaping with metacharacters in path
    desktop = tmp_path / "Desktop"
    with monkeypatch.context() as mp:
        mp.setattr(setup_core.os, "name", "posix")
        mp.setattr(setup_core.shutil, "which", lambda _n: '/opt/my $path/`odd`/sitaka-research')

        mp.setattr(setup_core.sys, "platform", "darwin")
        res_mac = setup_core.create_desktop_shortcut(desktop_dir=desktop)
        assert res_mac["ok"] is True
        mac_text = Path(res_mac["path"]).read_text(encoding="utf-8")
        assert "'/opt/my $path/`odd`/sitaka-research' setup --gui" in mac_text

        mp.setattr(setup_core.sys, "platform", "linux")
        res_lin = setup_core.create_desktop_shortcut(desktop_dir=desktop)
        assert res_lin["ok"] is True
        lin_text = Path(res_lin["path"]).read_text(encoding="utf-8")
        assert 'Exec="/opt/my \\$path/\\`odd\\`/sitaka-research" setup --gui' in lin_text

    # Test Windows .cmd desktop shortcut quoting without spawning a shell subprocess
    with monkeypatch.context() as mp:
        mp.setattr(setup_core.os, "name", "nt")
        mp.setattr(setup_core.shutil, "which", lambda _n: r"C:\Users\100%scholar\bin\sitaka-research.exe")
        mp.setattr(setup_core.Path, "home", lambda: r"C:\Users\100%scholar")
        mp.setattr(
            setup_core.subprocess,
            "run",
            lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("Windows shortcut must not invoke subprocess")),
        )
        res_win = setup_core.create_desktop_shortcut(desktop_dir=desktop)
    assert res_win["ok"] is True
    win_path = Path(res_win["path"])
    assert win_path.name == "Sitaka Setup Wizard.cmd"
    win_bytes = win_path.read_bytes()
    assert b"\r\n" in win_bytes
    win_text = win_bytes.decode("utf-8")
    assert 'start "" /min /d "C:\\Users\\100%%scholar" "C:\\Users\\100%%scholar\\bin\\sitaka-research.exe" setup --gui' in win_text


def test_resolve_desktop_dir_uses_winreg_without_subprocess(tmp_path: Path, monkeypatch) -> None:
    import ntpath
    import sys
    import types

    real_path_cls = type(tmp_path)
    redirected = tmp_path / "OneDrive" / "Desktop"
    reg_desktop = "%SITAKA_TEST_HOME%/OneDrive/Desktop"

    class FakeKey:
        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

    fake_winreg = types.SimpleNamespace(
        HKEY_CURRENT_USER=1,
        OpenKey=lambda hive, subkey: FakeKey(),
        QueryValueEx=lambda key, name: (reg_desktop, 2),
    )
    with monkeypatch.context() as mp:
        mp.setattr(setup_core.os, "name", "nt")
        mp.setattr(setup_core.os.path, "expandvars", ntpath.expandvars)
        mp.setattr(setup_core, "Path", real_path_cls)
        mp.setenv("SITAKA_TEST_HOME", str(tmp_path))
        mp.setitem(sys.modules, "winreg", fake_winreg)
        mp.setattr(
            setup_core.subprocess,
            "run",
            lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("_resolve_desktop_dir must not invoke subprocess")),
        )
        resolved = setup_core._resolve_desktop_dir()
    assert resolved == redirected















def test_install_mendeley_mcp_uses_isolated_venv_and_reports_pip_failure(tmp_path: Path, monkeypatch) -> None:
    server_bin, auth_bin = setup_core.mendeley_mcp_paths(tmp_path)
    calls: list[list[str]] = []
    exit_codes = {"pip": 0}

    def fake_run(cmd, *args, **kwargs):
        calls.append([str(c) for c in cmd])
        if "venv" in cmd:
            server_bin.parent.mkdir(parents=True, exist_ok=True)
            for path in (server_bin, auth_bin):
                path.write_text("", encoding="utf-8")
        code = exit_codes["pip"] if "pip" in cmd else 0
        return setup_core.subprocess.CompletedProcess(
            cmd, code, stdout="", stderr="boom https://example.invalid/?token=sekret"
        )

    monkeypatch.setattr(setup_core.subprocess, "run", fake_run)
    assert setup_core.install_mendeley_mcp(tmp_path, quiet=True) == (server_bin, auth_bin)
    assert calls[-1][1:] == ["-m", "pip", "install", "mendeley-mcp==0.9.0"]
    assert not any("login" in call for call in calls)

    exit_codes["pip"] = 1
    with pytest.raises(RuntimeError, match="mendeley-mcp==0.9.0 failed") as exc_info:
        setup_core.install_mendeley_mcp(tmp_path, quiet=True)
    assert "sekret" not in str(exc_info.value)


def test_install_pubmed_and_mendeley_mcp_fast_path_skips_network_when_already_pinned(
    tmp_path: Path, monkeypatch
) -> None:
    # 1. pubmed-mcp already at exact pinned commit with venv + mcp dist-info + server.py
    pm_dir = tmp_path / "pubmed-mcp"
    (pm_dir / ".git").mkdir(parents=True)
    pm_server = pm_dir / "server.py"
    pm_server.write_text("# ok\n", encoding="utf-8")
    pm_py = pm_dir / ".venv" / ("Scripts/python.exe" if setup_core.os.name == "nt" else "bin/python")
    pm_py.parent.mkdir(parents=True)
    pm_py.write_text("", encoding="utf-8")
    (pm_dir / ".venv" / "Lib" / "site-packages" / "mcp-1.9.0.dist-info").mkdir(parents=True)

    pm_cmds: list[list[str]] = []

    def fake_pm_run(cmd, *args, **kwargs):
        pm_cmds.append([str(c) for c in cmd])
        if "rev-parse" in cmd:
            return setup_core.subprocess.CompletedProcess(cmd, 0, stdout=setup_core.PUBMED_MCP_COMMIT + "\n", stderr="")
        raise AssertionError(f"Unexpected network/install command on already-pinned pubmed-mcp: {cmd}")

    monkeypatch.setattr(setup_core.subprocess, "run", fake_pm_run)
    assert setup_core.install_pubmed_mcp(pm_dir, quiet=True) == (pm_py.resolve(), pm_server.resolve())
    assert len(pm_cmds) == 1 and "rev-parse" in pm_cmds[0]

    # 2. mendeley-mcp already at exact pinned version 0.9.0
    mn_dir = tmp_path / "mendeley-mcp"
    mn_srv, mn_auth = setup_core.mendeley_mcp_paths(mn_dir)
    mn_srv.parent.mkdir(parents=True)
    mn_srv.write_text("", encoding="utf-8")
    mn_auth.write_text("", encoding="utf-8")
    (mn_dir / ".venv" / "Lib" / "site-packages" / "mendeley_mcp-0.9.0.dist-info").mkdir(parents=True)

    monkeypatch.setattr(
        setup_core.subprocess,
        "run",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("pip must not run when mendeley-mcp==0.9.0 is installed")),
    )
    assert setup_core.install_mendeley_mcp(mn_dir, quiet=True) == (mn_srv, mn_auth)


def test_stage4_skips_mendeley_where_it_already_runs_and_never_logs_in(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    cfg = tmp_path / ".gemini" / "config" / "mcp_config.json"
    cfg.parent.mkdir(parents=True)
    cfg.write_text(json.dumps({"mcpServers": {"mendeley": {"command": "mendeley-mcp"}}}), encoding="utf-8")
    server_bin, auth_bin = setup_core.mendeley_mcp_paths()

    def no_subprocess(*args, **kwargs):
        raise AssertionError("Stage 4 must not start mendeley-auth")

    monkeypatch.setattr(setup_core.subprocess, "run", no_subprocess)
    monkeypatch.setattr(setup_core, "install_mendeley_mcp", lambda *a, **k: (server_bin, auth_bin))
    before = cfg.read_text(encoding="utf-8")
    env = tmp_path / ".env"
    entry = {"command": str(server_bin), "args": []}
    hosts = ["antigravity", "cursor"]
    preview = setup_core.preview_or_apply_stage4_mcp(["mendeley"], hosts, dry_run=True, env_path=env)
    assert preview["preview"]["antigravity"]["mcpServers"] == {}
    assert preview["preview"]["cursor"]["mcpServers"] == {"mendeley-mcp": entry}
    assert len(preview["warnings"]) == 1 and "'mendeley'" in preview["warnings"][0]

    applied = setup_core.preview_or_apply_stage4_mcp(["10"], hosts, dry_run=False, env_path=env)
    assert applied["ok"] is True and [r["status"] for r in applied["results"]] == ["skipped", "merged"]
    assert cfg.read_text(encoding="utf-8") == before
    cursor_cfg = setup_core._json_host_path("cursor")
    assert json.loads(cursor_cfg.read_text(encoding="utf-8"))["mcpServers"] == {"mendeley-mcp": entry}

    # Every selected app already has it: nothing is installed, and other servers still go in.
    monkeypatch.setattr(setup_core, "install_mendeley_mcp", no_subprocess)
    only = setup_core.preview_or_apply_stage4_mcp(["mendeley"], ["antigravity"], dry_run=False, env_path=env)
    assert only["ok"] is True and only["mcps"] == [] and cfg.read_text(encoding="utf-8") == before
    setup_core.preview_or_apply_stage4_mcp(["mendeley", "hal-mcp"], ["antigravity"], dry_run=False, env_path=env)
    assert set(json.loads(cfg.read_text(encoding="utf-8"))["mcpServers"]) == {"mendeley", "hal-mcp"}


def test_mendeley_duplicates_ignore_disabled_entries(tmp_path: Path, monkeypatch) -> None:
    _fake_home(tmp_path, monkeypatch)
    cfg = setup_core._json_host_path("cursor")
    cfg.parent.mkdir(parents=True)

    def found(**servers) -> dict:
        cfg.write_text(json.dumps({"mcpServers": servers}), encoding="utf-8")
        return setup_core.find_mendeley_duplicates(["cursor", "claude"])

    on, off = {"command": "x/mendeley-mcp"}, {"command": "x/mendeley-mcp", "disabled": True}
    assert found(**{"mendeley-mcp": on}) == {}
    assert found(mendeley=on) == {"cursor": {"name": "mendeley", "both": False}}
    assert found(**{"my-refs": on, "mendeley-mcp": on}) == {"cursor": {"name": "my-refs", "both": True}}
    assert found(**{"mendeley": on, "mendeley-mcp": off}) == {"cursor": {"name": "mendeley", "both": False}}
    assert found(**{"mendeley": off, "mendeley-mcp": on}) == {}


def test_mendeley_duplicates_codex_and_hermes(tmp_path: Path, monkeypatch) -> None:
    _fake_home(tmp_path, monkeypatch)
    codex_cfg = tmp_path / ".codex" / "config.toml"
    codex_cfg.parent.mkdir(parents=True)
    codex_cfg.write_text(
        '[mcp_servers.mendeley]\ncommand = "mendeley-mcp"\n',
        encoding="utf-8",
    )
    assert setup_core.find_mendeley_duplicates(["codex"]) == {"codex": {"name": "mendeley", "both": False}}

    codex_cfg.write_text(
        '[mcp_servers."my-refs"]\ncommand = "C:/bin/mendeley-mcp.exe"\n\n[mcp_servers.mendeley-mcp]\ncommand = "x"\n',
        encoding="utf-8",
    )
    assert setup_core.find_mendeley_duplicates(["codex"]) == {"codex": {"name": "my-refs", "both": True}}

    codex_cfg.write_text(
        '[mcp_servers.mendeley]\ncommand = "mendeley-mcp"\nenabled = false\n\n[mcp_servers.mendeley-mcp]\ncommand = "x"\n',
        encoding="utf-8",
    )
    assert setup_core.find_mendeley_duplicates(["codex"]) == {}

    hermes_cfg = tmp_path / ".hermes" / "config.yaml"
    hermes_cfg.parent.mkdir(parents=True)
    hermes_cfg.write_text(
        "mcp_servers:\n"
        "  mendeley:\n"
        "    command: mendeley-mcp\n",
        encoding="utf-8",
    )
    assert setup_core.find_mendeley_duplicates(["hermes"]) == {"hermes": {"name": "mendeley", "both": False}}

    hermes_cfg.write_text(
        "mcp_servers:\n"
        "  my-refs:\n"
        '    command: "/opt/bin/mendeley-mcp"\n'
        "  mendeley-mcp:\n"
        "    command: other\n",
        encoding="utf-8",
    )
    assert setup_core.find_mendeley_duplicates(["hermes"]) == {"hermes": {"name": "my-refs", "both": True}}

    hermes_cfg.write_text(
        "mcp_servers:\n"
        "  mendeley:\n"
        "    command: mendeley-mcp\n"
        "    enabled: false\n"
        "  mendeley-mcp:\n"
        "    command: other\n",
        encoding="utf-8",
    )
    assert setup_core.find_mendeley_duplicates(["hermes"]) == {}

    hermes_cfg.write_text(
        "mcp_servers:\n"
        "  mendeley:\n"
        "    command: mendeley-mcp\n"
        "    disabled: true\n",
        encoding="utf-8",
    )
    assert setup_core.find_mendeley_duplicates(["hermes"]) == {}


def test_cli_stage4_skips_mendeley_where_it_already_runs(tmp_path: Path, monkeypatch, capsys) -> None:
    _fake_home(tmp_path, monkeypatch)
    cfg = setup_core._json_host_path("cursor")
    cfg.parent.mkdir(parents=True)
    cfg.write_text('{"mcpServers": {"mendeley": {"command": "mendeley-mcp"}}}', encoding="utf-8")
    monkeypatch.setattr(setup_wizard, "install_mendeley_mcp", lambda *a, **k: pytest.fail("must not install"))
    setup_wizard.run_stage_4_mcp([], ["cursor"], selected_mcp_ids=["mendeley", "hal-mcp"])
    assert "[SKIP] cursor: skipped mendeley-mcp" in capsys.readouterr().out
    assert set(json.loads(cfg.read_text(encoding="utf-8"))["mcpServers"]) == {"mendeley", "hal-mcp"}


def test_mendeley_auth_status_never_exposes_values(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert setup_core.check_mendeley_auth_status() is False
    creds = tmp_path / ".config" / "mendeley-mcp" / "credentials.json"
    creds.parent.mkdir(parents=True)
    creds.write_text("not json", encoding="utf-8")
    assert setup_core.check_mendeley_auth_status() is False
    creds.write_text(json.dumps({"client_id": "98765", "client_secret": "top_sekret"}), encoding="utf-8")
    state = setup_core.get_wizard_state(tmp_path / ".env")
    assert state["mcp_prereqs"]["mendeley_auth"] is True
    assert "98765" not in json.dumps(state) and "top_sekret" not in json.dumps(state)


def test_offer_mendeley_login_passes_secret_through_env_only(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    answers = iter(["y", "12345"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    monkeypatch.setattr(setup_wizard.getpass, "getpass", lambda _: "top_sekret")
    seen: dict = {}

    def fake_run(cmd, **kwargs):
        seen.update(cmd=cmd, env=kwargs["env"])
        return setup_wizard.subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(setup_wizard.subprocess, "run", fake_run)
    setup_wizard._offer_mendeley_login(tmp_path / "mendeley-auth")
    assert seen["cmd"] == [str(tmp_path / "mendeley-auth"), "login"]
    assert (seen["env"]["MENDELEY_CLIENT_ID"], seen["env"]["MENDELEY_CLIENT_SECRET"]) == ("12345", "top_sekret")
    assert "top_sekret" not in capsys.readouterr().out

    seen.clear()
    monkeypatch.setattr("builtins.input", lambda _: "")
    setup_wizard._offer_mendeley_login(tmp_path / "mendeley-auth")
    assert not seen


def _fake_home(tmp_path: Path, monkeypatch, tools: tuple[str, ...] = ()) -> Path:
    monkeypatch.setattr(setup_core.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(setup_core.shutil, "which", lambda name, *a, **k: name if name in tools else None)
    return tmp_path


def _catalog(home: Path) -> dict[str, dict]:
    return {m["id"]: m for m in setup_core.get_wizard_state(home / ".env")["mcp_catalog"]}


def _save_mendeley_login(home: Path) -> Path:
    creds = home / ".config" / "mendeley-mcp" / "credentials.json"
    creds.parent.mkdir(parents=True)
    creds.write_text('{"client_id": "secret-client-id"}', encoding="utf-8")
    return creds


def test_mcp_readiness_without_tools_keys_or_logins(tmp_path: Path, monkeypatch) -> None:
    home = _fake_home(tmp_path, monkeypatch)
    status = {mid: m["status"] for mid, m in _catalog(home).items()}
    assert status == {
        "sitaka-mcp": "ready",
        "hal-mcp": "ready",
        "shamela-mcp": "ready",
        "serpapi-mcp": "needs_key",
        "openalex-mcp": "needs_login",
        "mendeley-mcp": "needs_login",
        "pubmed-mcp": "needs_tool",
        "arxiv-mcp-server": "needs_tool",
        "paper-search-mcp": "needs_tool",
        "scix-mcp": "needs_tool",
    }


def test_mcp_readiness_and_installed_hosts_after_setup(tmp_path: Path, monkeypatch) -> None:
    home = _fake_home(tmp_path, monkeypatch, tools=("git", "uvx", "npx"))
    assert _catalog(home)["scix-mcp"]["missing"] == [{"kind": "key", "name": "NASA_ADS_API_KEY"}]
    ads_val = "ads-secret-fixture"
    serp_val = "serp-secret-fixture"
    (home / ".env").write_text(f"NASA_ADS_API_KEY={ads_val}\nSERPAPI_API_KEY={serp_val}\n", encoding="utf-8")
    _save_mendeley_login(home)
    server_bin = setup_core.mendeley_mcp_paths()[0]
    server_bin.parent.mkdir(parents=True)
    server_bin.write_bytes(b"")
    for host, text in {
        "antigravity": '{"mcpServers": {"hal-mcp": {}}}',
        "opencode": '{"mcp": {"hal-mcp": {}}}',
        "cursor": "{broken",
    }.items():
        cfg = setup_core._json_host_path(host)
        cfg.parent.mkdir(parents=True)
        cfg.write_text(text, encoding="utf-8")
    (home / ".codex").mkdir()
    (home / ".codex" / "config.toml").write_text("[mcp_servers.hal-mcp]\nurl = 'x'\n", encoding="utf-8")
    (home / ".hermes").mkdir()
    (home / ".hermes" / "config.yaml").write_text(
        "mcp_servers:\n  hal-mcp:\n    url: x\nother:\n  pubmed-mcp: 1\n", encoding="utf-8"
    )

    catalog = _catalog(home)
    assert {mid for mid, m in catalog.items() if m["status"] != "ready"} == {"openalex-mcp"}
    assert catalog["pubmed-mcp"]["note"].startswith("NCBI key is optional")
    assert sorted(catalog["hal-mcp"]["installed_hosts"]) == ["antigravity", "codex", "hermes", "opencode"]
    assert catalog["pubmed-mcp"]["installed_hosts"] == []
    assert catalog["mendeley-mcp"]["venv_installed"] is True
    dumped = json.dumps(catalog)
    assert "ads-secret" not in dumped and "serp-secret" not in dumped and "secret-client-id" not in dumped


def test_uninstall_mcp_previews_then_removes_only_selected_entries_with_backup(tmp_path: Path, monkeypatch) -> None:
    home = _fake_home(tmp_path, monkeypatch)
    cfg = setup_core._json_host_path("antigravity")
    cfg.parent.mkdir(parents=True)
    original = '{"theme": "dark", "mcpServers": {"mendeley-mcp": {"command": "x"}, "mine": {"command": "y"}}}'
    cfg.write_text(original, encoding="utf-8")
    (home / ".codex").mkdir()
    (home / ".codex" / "config.toml").write_text("[mcp_servers.mendeley-mcp]\n", encoding="utf-8")
    creds = _save_mendeley_login(home)
    install_dir = setup_core._mcp_install_dir("mendeley-mcp")
    (install_dir / ".venv").mkdir(parents=True)

    preview = setup_core.preview_or_apply_uninstall_mcp(["mendeley-mcp"], ["antigravity", "codex", "cursor"], dry_run=True)
    assert [r["status"] for r in preview["results"]] == ["would_remove", "manual_cli", "not_found"]
    assert preview["results"][1]["commands"] == ["codex mcp remove mendeley-mcp"]
    assert cfg.read_text(encoding="utf-8") == original
    assert list(cfg.parent.iterdir()) == [cfg]

    applied = setup_core.preview_or_apply_uninstall_mcp(["mendeley-mcp"], ["antigravity"], dry_run=False)
    assert applied["ok"] and applied["results"][0]["removed"] == ["mendeley-mcp"]
    assert json.loads(cfg.read_text(encoding="utf-8")) == {"theme": "dark", "mcpServers": {"mine": {"command": "y"}}}
    backups = list(cfg.parent.glob("*.bak.*"))
    assert len(backups) == 1 and backups[0].read_text(encoding="utf-8") == original
    assert install_dir.is_dir() and creds.is_file()
    assert any("login is kept" in w for w in applied["warnings"])

    # Nothing left to remove: no rewrite, no extra backup.
    again = setup_core.preview_or_apply_uninstall_mcp(["mendeley-mcp"], ["antigravity"], dry_run=False)
    assert again["results"][0]["status"] == "not_found"
    assert len(list(cfg.parent.glob("*.bak.*"))) == 1


def test_uninstall_remove_venv_never_deletes_mendeley_login(tmp_path: Path, monkeypatch) -> None:
    home = _fake_home(tmp_path, monkeypatch)
    creds = _save_mendeley_login(home)
    install_dir = setup_core._mcp_install_dir("mendeley-mcp")
    (install_dir / ".venv").mkdir(parents=True)
    locked = install_dir / ".venv" / "readonly.txt"
    locked.write_text("x", encoding="utf-8")
    locked.chmod(0o444)
    pubmed_dir = setup_core._mcp_install_dir("pubmed-mcp")
    pubmed_dir.mkdir()
    (home / ".codex").mkdir()
    codex_cfg = home / ".codex" / "config.toml"
    codex_cfg.write_text("[mcp_servers.mendeley-mcp]\n", encoding="utf-8")

    def uninstall(dry_run: bool) -> dict:
        return setup_core.preview_or_apply_uninstall_mcp(
            ["mendeley-mcp"], ["antigravity"], dry_run=dry_run, remove_venv=True
        )["venvs"][0]

    assert uninstall(False)["status"] == "skipped", "another host still runs this environment"
    assert install_dir.is_dir()
    codex_cfg.write_text("", encoding="utf-8")
    assert uninstall(True)["status"] == "would_remove" and install_dir.is_dir()
    assert uninstall(False)["status"] == "removed"
    assert sorted(p.name for p in install_dir.parent.iterdir()) == ["pubmed-mcp"]
    assert creds.read_text(encoding="utf-8") == '{"client_id": "secret-client-id"}'


def test_uninstall_reports_corrupt_config_without_touching_it(tmp_path: Path, monkeypatch) -> None:
    _fake_home(tmp_path, monkeypatch)
    cfg = setup_core._json_host_path("cursor")
    cfg.parent.mkdir(parents=True)
    cfg.write_text("{broken", encoding="utf-8")
    for dry_run in (True, False):
        res = setup_core.preview_or_apply_uninstall_mcp(["hal-mcp"], ["cursor"], dry_run=dry_run)
        assert res["ok"] is False and res["results"][0]["status"] == "error"
    assert cfg.read_text(encoding="utf-8") == "{broken"
    assert setup_core.preview_or_apply_uninstall_mcp([], ["cursor"], dry_run=True)["ok"] is False


def test_uninstall_cli_flags_and_dry_run(tmp_path: Path, monkeypatch, capsys) -> None:
    _fake_home(tmp_path, monkeypatch)
    cfg = setup_core._json_host_path("cursor")
    cfg.parent.mkdir(parents=True)
    cfg.write_text('{"mcpServers": {"hal-mcp": {}}}', encoding="utf-8")
    env_file = tmp_path / ".env"
    base = ["--env", str(env_file), "--uninstall", "--mcp", "hal-mcp", "--platforms", "cursor"]
    monkeypatch.setattr(setup_wizard.sys, "stdin", io.StringIO(""))
    assert setup_wizard.main([*base, "--dry-run"]) == 0
    assert "Would remove hal-mcp" in capsys.readouterr().out
    assert "hal-mcp" in cfg.read_text(encoding="utf-8")
    assert setup_wizard.main(["--uninstall", "--mcp", "hal-mcp"]) == 1
    assert setup_wizard.main(["--remove-venv"]) == 1
    assert setup_wizard.main(["--uninstall", "--stage", "2", "--mcp", "hal-mcp", "--platforms", "cursor"]) == 1
    with monkeypatch.context() as terminal:
        terminal.setattr(setup_wizard.sys.stdin, "isatty", lambda: True, raising=False)
        assert setup_wizard.main(base) == 1, "no answer must cancel, not crash or remove"
        assert "hal-mcp" in cfg.read_text(encoding="utf-8")
    assert setup_wizard.main(base) == 0
    assert json.loads(cfg.read_text(encoding="utf-8")) == {"mcpServers": {}}
    assert not env_file.exists()


def _fake_mendeley_auth(tmp_path: Path, monkeypatch, script: str) -> None:
    """Run `python login` in tmp_path in place of `mendeley-auth login`."""
    _fake_home(tmp_path, monkeypatch)
    (tmp_path / "login").write_text(script, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(setup_core, "find_mendeley_auth", lambda: Path(sys.executable))
    monkeypatch.setattr(setup_core, "MENDELEY_LOGIN_PORT", 0)


def _wait_for_login(done) -> dict:
    deadline = time.monotonic() + 20
    while not done(res := setup_core.mendeley_login_status()):
        assert time.monotonic() < deadline, res
        time.sleep(0.05)
    return res


def test_mendeley_login_passes_the_secret_only_through_the_child_environment(tmp_path: Path, monkeypatch) -> None:
    _fake_mendeley_auth(
        tmp_path,
        monkeypatch,
        "import os, sys\n"
        "assert os.environ['MENDELEY_CLIENT_ID'] == '12345' and os.environ['MENDELEY_CLIENT_SECRET'] == 's3cret-value'\n"
        "assert 's3cret-value' not in ' '.join(sys.argv)\n",
    )
    try:
        started = setup_core.run_mendeley_login_action("start", " 12345 ", "s3cret-value\n")
        assert started["ok"] is True
        done = _wait_for_login(lambda r: r["status"] != "waiting")
        assert done == {"ok": True, "status": "success", "message": "Mendeley login saved."}
        assert "MENDELEY_CLIENT_SECRET" not in os.environ
        assert not any("s3cret-value" in p.read_text("utf-8", "ignore") for p in tmp_path.rglob("*") if p.is_file() and p.name != "login")
    finally:
        assert setup_core.cancel_mendeley_login()["status"] == "idle"


def test_mendeley_login_waits_cancels_and_hides_helper_output(tmp_path: Path, monkeypatch) -> None:
    url = "https://api.mendeley.com/oauth/authorize?client_id=12345&state=x"
    _fake_mendeley_auth(tmp_path, monkeypatch, f"import time\nprint('visit:\\n{url}\\n', flush=True)\ntime.sleep(60)\n")
    setup_core.start_mendeley_login("12345", "s3cret")
    assert _wait_for_login(lambda r: r.get("auth_url"))["auth_url"] == url
    proc = setup_core._mendeley_login["proc"]
    assert setup_core.start_mendeley_login("12345", "s3cret")["status"] == "waiting"
    assert setup_core._mendeley_login["proc"] is proc, "a second click must not start a second login"
    assert setup_core.run_mendeley_login_action("cancel") == {"ok": True, "status": "idle", "message": ""}
    assert proc.poll() is not None

    (tmp_path / "login").write_text("print('Token exchange failed: s3cret'); raise SystemExit(1)", encoding="utf-8")
    setup_core.start_mendeley_login("12345", "s3cret")
    failed = _wait_for_login(lambda r: r["status"] != "waiting")
    assert failed["ok"] is False and "rejected the Client ID" in failed["message"] and "s3cret" not in str(failed)
    setup_core.cancel_mendeley_login()


def test_mendeley_login_rejects_bad_input_before_starting_anything(tmp_path: Path, monkeypatch) -> None:
    _fake_mendeley_auth(tmp_path, monkeypatch, "raise SystemExit('must not run')")
    for args in (("start", "me@example.org", "x"), ("start", "12345", ""), ("start", "12345", "a b"), ("start", 1, "x"), ("nope",)):
        assert setup_core.run_mendeley_login_action(*args)["status"] == "failed"
    assert setup_core.mendeley_login_status()["status"] == "idle"


def test_stage4_openalex_mcp_uses_bridge_for_antigravity_only(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.delenv("SITAKA_OPENALEX_OAUTH_PATH", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("", encoding="utf-8")

    # Dry-run preview for antigravity + claude
    prev = setup_core.preview_or_apply_stage4_mcp(
        ["openalex-mcp"],
        ["antigravity", "claude"],
        dry_run=True,
        env_path=env_file,
    )
    assert prev["ok"] is True
    ag_oa = prev["preview"]["antigravity"]["mcpServers"]["openalex-mcp"]
    assert ag_oa["args"] == ["-m", "sitaka_research.cli", "openalex-bridge"]
    assert "command" in ag_oa and "serverUrl" not in ag_oa
    assert prev["preview"]["claude"]["mcpServers"]["openalex-mcp"] == {
        "type": "http",
        "url": "https://mcp.openalex.org/mcp",
    }

    # Apply and verify written Antigravity config
    applied = setup_core.preview_or_apply_stage4_mcp(
        ["openalex-mcp"],
        ["antigravity", "claude"],
        dry_run=False,
        env_path=env_file,
    )
    assert applied["ok"] is True
    ag_cfg = json.loads((tmp_path / ".gemini" / "config" / "mcp_config.json").read_text(encoding="utf-8"))
    assert ag_cfg["mcpServers"]["openalex-mcp"]["args"] == ["-m", "sitaka_research.cli", "openalex-bridge"]
    claude_cfg = json.loads((tmp_path / ".claude.json").read_text(encoding="utf-8"))
    assert claude_cfg["mcpServers"]["openalex-mcp"] == {
        "type": "http",
        "url": "https://mcp.openalex.org/mcp",
    }

    # Readiness stays needs_login when multi-host (antigravity + claude), and becomes ready only for antigravity-only bridge
    assert setup_core.mcp_readiness("openalex-mcp", {}, installed_hosts=["antigravity"])["status"] == "needs_login"
    oa_tok = tmp_path / ".sitaka" / "openalex_oauth.json"
    oa_tok.parent.mkdir(parents=True, exist_ok=True)
    oa_tok.write_text(json.dumps({"access_token": "tok_123", "refresh_token": "ref_456"}), encoding="utf-8")
    assert setup_core.antigravity_openalex_transport() == "bridge"
    assert setup_core.mcp_readiness("openalex-mcp", {}, installed_hosts=["antigravity"])["status"] == "ready"
    assert setup_core.mcp_readiness("openalex-mcp", {}, installed_hosts=["antigravity", "claude"])["status"] == "needs_login"
    assert setup_core.mcp_readiness("openalex-mcp", {}, installed_hosts=["claude"])["status"] == "needs_login"

    # Legacy Antigravity direct serverUrl entry must NOT be marked ready even with bridge token
    ag_cfg_path = tmp_path / ".gemini" / "config" / "mcp_config.json"
    ag_cfg_path.write_text(
        json.dumps({"mcpServers": {"openalex-mcp": {"serverUrl": "https://mcp.openalex.org/mcp"}}}),
        encoding="utf-8",
    )
    assert setup_core.antigravity_openalex_transport() == "direct"
    legacy_readiness = setup_core.mcp_readiness("openalex-mcp", {}, installed_hosts=["antigravity"])
    assert legacy_readiness["status"] == "needs_login"
    assert "legacy direct" in legacy_readiness["missing"][0]["name"]


def test_resolve_sitaka_python_preserves_venv_path_without_resolving_symlink(tmp_path: Path, monkeypatch) -> None:
    venv_dir = tmp_path / ".venv" / ("Scripts" if os.name == "nt" else "bin")
    venv_dir.mkdir(parents=True, exist_ok=True)
    venv_py = venv_dir / ("python.exe" if os.name == "nt" else "python")
    venv_py.write_text("", encoding="utf-8")

    # Ensure Path.resolve() is not used to dereference the venv interpreter symlink
    monkeypatch.setattr(Path, "resolve", lambda self, strict=False: Path("/usr/bin/python3.11"))
    resolved = setup_core._resolve_sitaka_python(repo_root=tmp_path)
    assert resolved == os.path.abspath(str(venv_py))
    assert ".venv" in resolved


def test_stage4_cli_dry_run_shows_openalex_bridge_for_antigravity_and_ui_synced(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(setup_wizard, "_print_mcp_prereq_status", lambda: (True, True))

    setup_wizard.run_stage_4_mcp(
        [],
        default_platforms=["antigravity"],
        selected_mcp_ids=["openalex-mcp"],
        dry_run=True,
    )
    out = capsys.readouterr().out
    assert "[DRY-RUN]" in out
    assert "openalex-bridge" in out

    ui_html = (
        Path(__file__).resolve().parents[1] / "src" / "sitaka_research" / "ui" / "setup_wizard.html"
    ).read_text(encoding="utf-8")
    assert "sitaka-research openalex-bridge login" in ui_html
    assert "legacy direct OpenAlex URL" in ui_html
    assert "Antigravity bridge saved" in ui_html
    assert "Other apps: sign in" in ui_html


def test_mendeley_wizard_state_install_action_and_terminal_ui(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    env_file = tmp_path / ".env"
    env_file.write_text("", encoding="utf-8")

    state = setup_core.get_wizard_state(env_file)
    assert state["host_os"] == ("windows" if os.name == "nt" else "posix")
    assert state["mendeley_auth_path"] == str(setup_core.mendeley_mcp_paths()[1])
    assert state["mendeley_auth_rel_home"] is not None
    assert state["mendeley_auth_rel_home"].startswith(".sitaka/mcp-servers/mendeley-mcp/.venv/")
    assert state["mendeley_auth_tool"] is False

    installed_calls: list[bool] = []

    def _fake_install(*, quiet: bool = False):
        installed_calls.append(quiet)
        server_bin, auth_bin = setup_core.mendeley_mcp_paths()
        auth_bin.parent.mkdir(parents=True, exist_ok=True)
        server_bin.write_text("", encoding="utf-8")
        auth_bin.write_text("", encoding="utf-8")
        return server_bin, auth_bin

    monkeypatch.setattr(setup_core, "install_mendeley_mcp", _fake_install)
    res = setup_core.run_mendeley_login_action("install")
    assert res == {"ok": True, "status": "installed", "message": "mendeley-mcp installed."}
    assert installed_calls == [True]

    state_after = setup_core.get_wizard_state(env_file)
    assert state_after["mendeley_auth_tool"] is True

    ui_html = (
        Path(__file__).resolve().parents[1] / "src" / "sitaka_research" / "ui" / "setup_wizard.html"
    ).read_text(encoding="utf-8")
    assert "mendeley-cmd-code" in ui_html
    assert "btn-mendeley-install" in ui_html
    assert "btn-mendeley-check" in ui_html
    assert "data-mendeley-shell" in ui_html
    assert "%USERPROFILE%" in ui_html
    assert "$env:USERPROFILE" in ui_html
    assert "MENDELEY_CLIENT_SECRET" in ui_html
    assert "$HOME/" in ui_html
    assert "btn-mendeley-login" not in ui_html


def test_mask_secret_never_reveals_short_secrets() -> None:
    assert setup_core.mask_secret("  ") == ""
    assert setup_core.mask_secret("abcdefghi") == "****"
    assert setup_core.mask_secret("abcdefghijklmno") == "****"
    assert setup_core.mask_secret(" abcdefghijklmnop ") == "****mnop"
