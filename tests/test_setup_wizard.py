"""Unit tests for the 4-stage setup wizard, safe MCP merge, env sync, and 3-state live ping."""

from __future__ import annotations

import io
import json
import ssl
import urllib.error
from pathlib import Path

import pytest

from scripts import setup_wizard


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
    env_file = tmp_path / ".env"
    lines = [
        "OPENALEX_EMAIL=scholar@univ.edu",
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
        def __init__(self, rc: int):
            self.returncode = rc

    monkeypatch.setattr(setup_wizard.subprocess, "run", lambda cmd, **kw: Res(1) if "pip" in cmd else Res(0))
    with pytest.raises(RuntimeError, match="pip install"):
        setup_wizard.install_pubmed_mcp(install_dir)

    monkeypatch.setattr(setup_wizard.subprocess, "run", lambda cmd, **kw: Res(0))
    with pytest.raises(FileNotFoundError, match="server.py"):
        setup_wizard.install_pubmed_mcp(install_dir)


def test_mcp_pin_and_retry_paste_new_key(tmp_path: Path, monkeypatch) -> None:
    payloads = setup_wizard._build_mcp_payloads(
        selected_mcps=["paper-search-mcp"],
        env_map={},
        pubmed_paths=None,
        arxiv_storage=tmp_path,
    )
    assert payloads["paper-search-mcp"]["args"] == ["--with", "mcp<2", "paper-search-mcp"]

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
