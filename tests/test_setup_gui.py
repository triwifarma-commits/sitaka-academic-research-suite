"""Tests for the zero-dependency standalone desktop Setup Wizard server (setup_gui.py)."""

from __future__ import annotations

import http.client
import json
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from sitaka_research import setup_core, setup_gui


def _start_server(server: setup_gui.StandaloneWizardServer) -> threading.Thread:
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    return thread


def _bootstrap_session(server: setup_gui.StandaloneWizardServer) -> str:
    status, hdrs, _ = _http_request(
        server.port,
        "GET",
        f"/launch?code={server.bootstrap_code}",
    )
    assert status == 303
    cookie_header = hdrs.get("set-cookie", "")
    assert "sitaka_sid=" in cookie_header
    return cookie_header.split(";", 1)[0]


def _http_request(
    port: int,
    method: str,
    path: str,
    *,
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
) -> tuple[int, dict[str, str], bytes]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        hdrs = dict(headers or {})
        conn.putrequest(method, path, skip_host="Host" in hdrs)
        for k, v in hdrs.items():
            conn.putheader(k, v)
        if body is not None and "Content-Length" not in hdrs:
            conn.putheader("Content-Length", str(len(body)))
        conn.endheaders()
        if body is not None:
            conn.send(body)
        resp = conn.getresponse()
        data = resp.read()
        resp_headers = {k.lower(): v for k, v in resp.getheaders()}
        return resp.status, resp_headers, data
    finally:
        conn.close()


def test_render_standalone_html_injects_config_safely_and_keeps_disk_html_clean() -> None:
    raw = setup_gui._read_setup_wizard_html()
    assert setup_gui.STANDALONE_CONFIG_MARKER in raw
    assert "window.__SITAKA_STANDALONE__=" not in raw

    rendered = setup_gui.render_standalone_html(
        raw,
        {
            "token": "tok_</script><img src=x>&",
            "initialStage": "stage2",
            "initialPlatforms": ["antigravity", "claude"],
        },
    )
    assert setup_gui.STANDALONE_CONFIG_MARKER not in rendered
    assert "window.__SITAKA_STANDALONE__=" in rendered
    assert "tok_\\u003c/script\\u003e\\u003cimg src=x\\u003e\\u0026" in rendered


def test_http_security_guards_host_origin_fetch_site_and_token(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    server = setup_gui.StandaloneWizardServer(
        env_path=tmp_path / ".env",
        initial_stage="stage4",
        initial_platforms=["claude"],
        auto_shutdown=False,
    )
    thread = _start_server(server)
    opened_urls: list[str] = []
    monkeypatch.setattr(setup_gui.webbrowser, "open", lambda u: (opened_urls.append(u), True)[1])

    try:
        port = server.port

        # DNS rebinding Host rejection
        status, _, _ = _http_request(port, "GET", "/", headers={"Host": f"evil.example:{port}"})
        assert status == 403

        # Cross-site fetch rejection
        status, _, _ = _http_request(port, "GET", "/", headers={"Sec-Fetch-Site": "cross-site"})
        assert status == 403

        # Direct unauthenticated GET / must be rejected and never expose server.token
        status, _, body = _http_request(port, "GET", "/")
        assert status == 403
        assert server.token.encode("utf-8") not in body

        # Invalid bootstrap code must be rejected with 403 and no cookie
        status, hdrs, _ = _http_request(port, "GET", "/launch?code=wrong-code")
        assert status == 403
        assert "set-cookie" not in hdrs

        # Valid bootstrap code issues HttpOnly; SameSite=Strict cookie + 303 redirect and is single-use
        status, hdrs, _ = _http_request(port, "GET", f"/launch?code={server.bootstrap_code}")
        assert status == 303
        assert hdrs["location"] == "/"
        set_cookie = hdrs["set-cookie"]
        assert "httponly" in set_cookie.lower()
        assert "samesite=strict" in set_cookie.lower()
        assert "path=/" in set_cookie.lower()
        cookie = set_cookie.split(";", 1)[0]

        # Replaying consumed bootstrap code must fail
        status, _, _ = _http_request(port, "GET", f"/launch?code={server.bootstrap_code}")
        assert status == 403

        # Valid GET / with session cookie returns HTML + strict security headers (no CORS)
        status, hdrs, body = _http_request(port, "GET", "/", headers={"Cookie": cookie})
        assert status == 200
        assert hdrs["cache-control"] == "no-store"
        assert hdrs["x-frame-options"] == "DENY"
        assert hdrs["x-content-type-options"] == "nosniff"
        assert "frame-ancestors 'none'" in hdrs["content-security-policy"]
        assert "access-control-allow-origin" not in hdrs
        html_text = body.decode("utf-8")
        assert server.token in html_text
        assert '"initialStage": "stage4"' in html_text
        assert '"initialPlatforms": ["claude"]' in html_text

        # POST /api/tool without cookie (even with token) -> 403
        tool_body = json.dumps({"name": "setup_wizard_get_state", "arguments": {}}).encode("utf-8")
        status, _, _ = _http_request(
            port,
            "POST",
            "/api/tool",
            headers={"X-Sitaka-Token": server.token},
            body=tool_body,
        )
        assert status == 403

        # POST /api/tool with cookie but without token or wrong token -> 403
        status, _, _ = _http_request(port, "POST", "/api/tool", headers={"Cookie": cookie}, body=tool_body)
        assert status == 403

        status, _, _ = _http_request(
            port,
            "POST",
            "/api/tool",
            headers={"Cookie": cookie, "X-Sitaka-Token": "wrong-token"},
            body=tool_body,
        )
        assert status == 403

        # Valid token & cookie but cross-origin Origin -> 403
        status, _, _ = _http_request(
            port,
            "POST",
            "/api/tool",
            headers={"Cookie": cookie, "X-Sitaka-Token": server.token, "Origin": "https://evil.example"},
            body=tool_body,
        )
        assert status == 403

        # Non-allowlisted tool -> 400
        bad_tool = json.dumps({"name": "search_papers", "arguments": {"query": "test"}}).encode("utf-8")
        status, _, raw = _http_request(
            port,
            "POST",
            "/api/tool",
            headers={"Cookie": cookie, "X-Sitaka-Token": server.token},
            body=bad_tool,
        )
        assert status == 400
        assert "Unsupported wizard tool" in json.loads(raw)["error"]

        # /api/open-url rejects non-http(s) schemes
        for bad_url in ("javascript:alert(1)", "file:///C:/Windows/win.ini", "mailto:a@b.com", "https://a.com\r\nbad"):
            status, _, _ = _http_request(
                port,
                "POST",
                "/api/open-url",
                headers={"Cookie": cookie, "X-Sitaka-Token": server.token},
                body=json.dumps({"url": bad_url}).encode("utf-8"),
            )
            assert status == 400

        # /api/open-url accepts https URL and opens via default browser
        status, _, raw = _http_request(
            port,
            "POST",
            "/api/open-url",
            headers={"Cookie": cookie, "X-Sitaka-Token": server.token},
            body=json.dumps({"url": "https://openalex.org/settings/api-key"}).encode("utf-8"),
        )
        assert status == 200
        assert json.loads(raw) == {"ok": True, "opened": True}
        assert opened_urls == ["https://openalex.org/settings/api-key"]

        # POSIX launcher file creation and cleanup on server_close
        launcher_uri = server.create_posix_launcher_url()
        assert launcher_uri.startswith("file://")
        assert server._launcher_dir is not None and (server._launcher_dir / "launch.html").is_file()
        assert server.launch_url in (server._launcher_dir / "launch.html").read_text(encoding="utf-8")
        launcher_dir = server._launcher_dir
    finally:
        server.request_shutdown()
        thread.join(timeout=3)
        server.server_close()
    assert not launcher_dir.exists()


def test_standalone_api_tool_full_4_stage_roundtrip(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    env_file = tmp_path / ".env"
    monkeypatch.setattr(setup_core.Path, "home", lambda: tmp_path)

    tested_keys: list[tuple[str, str]] = []
    tested_openaire: list[tuple[str, str]] = []

    def fake_live_test(var: str, value: str) -> tuple[setup_core.PingStatus, str]:
        tested_keys.append((var, value))
        return "valid", "VALID (HTTP 200)"

    def fake_openaire_test(cid: str, csec: str) -> tuple[setup_core.PingStatus, str]:
        tested_openaire.append((cid, csec))
        return "valid", "VALID (HTTP 200)"

    monkeypatch.setattr(setup_core, "live_test_key", fake_live_test)
    monkeypatch.setattr(setup_core, "live_test_openaire_client_credentials", fake_openaire_test)

    server = setup_gui.StandaloneWizardServer(env_path=env_file, auto_shutdown=False)
    thread = _start_server(server)
    cookie = _bootstrap_session(server)

    def call_tool(name: str, arguments: dict[str, Any] | None = None) -> tuple[int, dict[str, Any]]:
        status, _, raw = _http_request(
            server.port,
            "POST",
            "/api/tool",
            headers={
                "Content-Type": "application/json",
                "Cookie": cookie,
                "X-Sitaka-Token": server.token,
                "Origin": f"http://127.0.0.1:{server.port}",
                "Sec-Fetch-Site": "same-origin",
            },
            body=json.dumps({"name": name, "arguments": arguments or {}}).encode("utf-8"),
        )
        return status, json.loads(raw)

    try:
        # 1. Initial state
        st_code, state = call_tool("setup_wizard_get_state")
        assert st_code == 200
        assert state["env_path"] == str(env_file)
        assert state["total_providers"] == 25

        # 2. Save shared email (Stage 1)
        st_code, email_res = call_tool("setup_wizard_save_email", {"email": "scholar@university.edu"})
        assert st_code == 200
        assert email_res["ok"] is True
        assert email_res["state"]["shared_email"] == "scholar@university.edu"

        # 3. Save API keys & tier (Stage 2/3)
        st_code, env_res = call_tool(
            "setup_wizard_save_env",
            {
                "updates": {
                    "SITAKA_TIER_MODE": "full",
                    "CORE_API_KEY": "core_secret_987654",
                    "OPENAIRE_CLIENT_ID": "oa_client_123456",
                    "OPENAIRE_CLIENT_SECRET": "oa_secret_654321",
                }
            },
        )
        assert st_code == 200
        assert env_res["ok"] is True
        assert env_res["state"]["vars"]["CORE_API_KEY"]["display"] == "core...7654"

        # 4. Live test saved key + OpenAIRE Basic pair
        st_code, ping_core = call_tool("setup_wizard_test_key", {"var": "CORE_API_KEY", "use_saved": True})
        assert st_code == 200
        assert ping_core["status"] == "valid"
        assert tested_keys == [("CORE_API_KEY", "core_secret_987654")]

        st_code, ping_oa = call_tool("setup_wizard_test_key", {"var": "OPENAIRE_CLIENT_SECRET", "use_saved": True})
        assert st_code == 200
        assert ping_oa["status"] == "valid"
        assert tested_openaire == [("oa_client_123456", "oa_secret_654321")]

        # 5. Stage 4 preview & apply
        st_code, preview = call_tool(
            "setup_wizard_preview_mcp",
            {"mcps": ["sitaka-mcp"], "hosts": ["antigravity", "hermes"]},
        )
        assert st_code == 200
        assert preview["ok"] is True
        assert preview["dry_run"] is True
        assert preview["preview"]["hermes"]["mode"] == "manual_cli"

        st_code, applied = call_tool(
            "setup_wizard_apply_mcp",
            {"mcps": ["sitaka-mcp"], "hosts": ["antigravity"]},
        )
        assert st_code == 200
        assert applied["ok"] is True
        cfg_file = tmp_path / ".gemini" / "config" / "mcp_config.json"
        assert cfg_file.is_file()
        assert "sitaka-mcp" in json.loads(cfg_file.read_text(encoding="utf-8"))["mcpServers"]

        # 6. Uninstall previews unless dry_run is explicitly false
        target = {"mcps": ["sitaka-mcp"], "hosts": ["antigravity"]}
        assert call_tool("setup_wizard_uninstall_mcp", {**target, "dry_run": None})[1]["dry_run"] is True
        assert "sitaka-mcp" in cfg_file.read_text(encoding="utf-8")
        st_code, removed = call_tool("setup_wizard_uninstall_mcp", {**target, "dry_run": False})
        assert st_code == 200 and removed["results"][0]["status"] == "removed"
        assert "sitaka-mcp" not in cfg_file.read_text(encoding="utf-8")
        assert call_tool("setup_wizard_uninstall_mcp", {"mcps": "all", "hosts": []})[0] == 400
    finally:
        server.request_shutdown()
        thread.join(timeout=3)
        server.server_close()


def test_sse_lifecycle_reload_cancels_shutdown_and_disconnect_shuts_down(tmp_path: Path) -> None:
    server = setup_gui.StandaloneWizardServer(
        env_path=tmp_path / ".env",
        auto_shutdown=True,
        shutdown_grace_seconds=0.35,
        sse_keepalive_seconds=0.06,
    )
    thread = _start_server(server)
    cookie = _bootstrap_session(server)

    def open_sse() -> http.client.HTTPConnection:
        conn = http.client.HTTPConnection("127.0.0.1", server.port, timeout=5)
        conn.request("GET", "/api/events", headers={"Cookie": cookie, "X-Sitaka-Token": server.token})
        resp = conn.getresponse()
        assert resp.status == 200
        line = resp.readline()
        assert b"connected" in line
        return conn

    try:
        conn1 = open_sse()
        conn1.close()

        # Reconnect immediately (simulating F5 page reload) before grace period expires.
        time.sleep(0.05)
        conn2 = open_sse()
        time.sleep(0.45)
        assert thread.is_alive(), "Server should stay alive when a reloaded client reconnects within grace period"

        # Closing final client triggers auto-shutdown cleanly.
        conn2.close()
        thread.join(timeout=2.5)
        assert not thread.is_alive(), "Server should auto-shutdown after final client disconnects"
    finally:
        server.request_shutdown()
        thread.join(timeout=2)
        server.server_close()


def test_explicit_shutdown_endpoint_stops_server_under_no_browser(tmp_path: Path) -> None:
    server = setup_gui.StandaloneWizardServer(env_path=tmp_path / ".env", auto_shutdown=False)
    thread = _start_server(server)
    cookie = _bootstrap_session(server)
    try:
        status, _, raw = _http_request(
            server.port,
            "POST",
            "/api/shutdown",
            headers={"Cookie": cookie, "X-Sitaka-Token": server.token},
            body=b"{}",
        )
        assert status == 200
        assert json.loads(raw) == {"ok": True}
        thread.join(timeout=2.5)
        assert not thread.is_alive()
    finally:
        server.server_close()


def test_launch_wizard_window_app_mode_and_browser_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    spawned: list[list[str]] = []

    def fake_popen(cmd: list[str], **_kwargs: Any) -> object:
        spawned.append(cmd)
        return object()

    monkeypatch.setattr(setup_gui, "find_app_mode_browser", lambda: "/usr/bin/chromium")
    monkeypatch.setattr(setup_gui.subprocess, "Popen", fake_popen)
    mode = setup_gui.launch_wizard_window("http://127.0.0.1:54321/")
    assert mode == "app_mode"
    assert spawned[0][0] == "/usr/bin/chromium"
    assert "--app=http://127.0.0.1:54321/" in spawned[0]

    # Fallback to webbrowser.open when Popen fails or no Chromium found
    opened: list[str] = []
    monkeypatch.setattr(setup_gui, "find_app_mode_browser", lambda: None)
    monkeypatch.setattr(setup_gui.webbrowser, "open", lambda u: (opened.append(u), True)[1])
    mode2 = setup_gui.launch_wizard_window("http://127.0.0.1:54321/")
    assert mode2 == "browser"
    assert opened == ["http://127.0.0.1:54321/"]

    monkeypatch.setattr(setup_gui.webbrowser, "open", lambda _u: False)
    assert setup_gui.launch_wizard_window("http://127.0.0.1:54321/") == "manual"


def test_find_app_mode_browser_windows_uses_which_then_app_paths_registry(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_edge = tmp_path / "msedge.exe"
    fake_edge.write_text("", encoding="utf-8")

    monkeypatch.setattr(setup_gui.os, "name", "nt")
    monkeypatch.setattr(setup_gui.shutil, "which", lambda name: str(fake_edge) if name == "msedge.exe" else None)
    assert setup_gui.find_app_mode_browser() == str(fake_edge)

    # When not on PATH, falls back to Windows App Paths registry helper without scanning profile folders.
    monkeypatch.setattr(setup_gui.shutil, "which", lambda _name: None)
    monkeypatch.setattr(
        setup_gui,
        "_find_windows_app_path",
        lambda exe: str(fake_edge) if exe == "chrome.exe" else None,
    )
    assert setup_gui.find_app_mode_browser() == str(fake_edge)

    monkeypatch.setattr(setup_gui, "_find_windows_app_path", lambda _exe: None)
    assert setup_gui.find_app_mode_browser() is None


def test_wizard_state_exposes_env_configured_when_key_comes_from_process_env(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    empty_env = tmp_path / ".env"
    empty_env.write_text("", encoding="utf-8")
    monkeypatch.setattr(setup_core, "load_env", lambda *_a, **_k: None)
    monkeypatch.setenv("CORE_API_KEY", "env_core_key_998877")

    state = setup_core.get_wizard_state(env_path=empty_env)
    core_row = next(r for r in state["providers"] if r["id"] == "core")
    core_var = state["vars"]["CORE_API_KEY"]

    assert core_row["status"] == "READY"
    assert core_var["configured"] is False
    assert core_var["env_configured"] is True
    assert core_var["env_display"] == "env_...8877"


def test_default_env_path_ignores_unrelated_cwd_dotenv(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_home = tmp_path / "home"
    fake_repo = tmp_path / "sitaka_repo"
    unrelated_cwd = tmp_path / "other_project"
    for d in (fake_home, fake_repo, unrelated_cwd):
        d.mkdir(parents=True)

    (unrelated_cwd / ".env").write_text("UNRELATED=1\n", encoding="utf-8")
    (fake_repo / ".env").write_text("CROSSREF_EMAIL=repo@univ.edu\n", encoding="utf-8")

    monkeypatch.setattr(setup_core.Path, "home", lambda: fake_home)
    monkeypatch.setattr(setup_core, "REPO_ROOT", fake_repo)
    monkeypatch.chdir(unrelated_cwd)

    assert setup_core.default_env_path() == fake_repo / ".env"

    # Explicit user-level ~/.config/sitaka-research/.env takes precedence when present.
    home_cfg = fake_home / ".config" / "sitaka-research" / ".env"
    home_cfg.parent.mkdir(parents=True)
    home_cfg.write_text("CROSSREF_EMAIL=home@univ.edu\n", encoding="utf-8")
    assert setup_core.default_env_path() == home_cfg


def test_install_skills_for_hosts_dry_run_and_atomic_stage_and_swap(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_home = tmp_path / "home"
    fake_home.mkdir()
    monkeypatch.setattr(setup_core.Path, "home", lambda: fake_home)

    # Pre-seed a legacy workflows/ folder to verify automatic cleanup.
    legacy_dir = fake_home / ".gemini" / "config" / "skills" / "sitaka-academic-research-suite" / "workflows"
    legacy_dir.mkdir(parents=True)
    (legacy_dir / "old.md").write_text("legacy", encoding="utf-8")

    preview = setup_core.install_skills_for_hosts(["antigravity", "shared"], dry_run=True)
    assert preview["ok"] is True
    assert preview["dry_run"] is True
    assert len(preview["preview"]) == 2
    assert preview["top_level_skills"] == 12
    assert legacy_dir.exists()  # dry-run must not modify disk

    applied = setup_core.install_skills_for_hosts(["antigravity", "shared"], dry_run=False)
    assert applied["ok"] is True
    assert len(applied["results"]) == 2
    assert all(r["status"] == "installed" and r["top_level_skills"] == 12 for r in applied["results"])

    ag_suite = fake_home / ".gemini" / "config" / "skills" / "sitaka-academic-research-suite"
    assert (ag_suite / "SKILL.md").is_file()
    assert (ag_suite / "gsd" / "README.md").is_file()
    assert not legacy_dir.exists()
    assert (ag_suite.parent / "sitaka-research" / "SKILL.md").is_file()
    assert (fake_home / ".agents" / "skills" / "sitaka-academic-research-suite" / "SKILL.md").is_file()

    # No leftover temporary stage directories.
    assert not list(ag_suite.glob(".sitaka-stage-*"))
    assert not list(ag_suite.parent.glob(".sitaka-cmd-stage-*"))


def test_stage4_unified_skills_and_stage5_quick_check_endpoints(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_home = tmp_path / "home"
    fake_home.mkdir()
    env_file = tmp_path / ".env"
    env_file.write_text("CROSSREF_EMAIL=scholar@univ.edu\n", encoding="utf-8")
    monkeypatch.setattr(setup_core.Path, "home", lambda: fake_home)

    async def fake_verify_doi(doi: str, include_citations: bool = False) -> dict[str, Any]:
        return {
            "status": "VERIFIED",
            "canonical_doi": doi,
            "paper": {"title": "Sample Verified Paper", "year": 2013, "venue": "Nature"},
            "integrity": {"oa_pdf_url": "https://example.org/paper.pdf"},
        }

    monkeypatch.setattr(setup_gui, "verify_doi", fake_verify_doi)
    monkeypatch.setattr(
        setup_gui,
        "create_desktop_shortcut",
        lambda: {"ok": True, "path": str(fake_home / "Desktop" / "Sitaka Setup Wizard.cmd"), "message": "Created"},
    )

    server = setup_gui.StandaloneWizardServer(env_path=env_file, initial_stage="stage5", auto_shutdown=False)
    thread = _start_server(server)
    cookie = _bootstrap_session(server)

    def call_tool(name: str, arguments: dict[str, Any] | None = None) -> tuple[int, dict[str, Any]]:
        status, _, raw = _http_request(
            server.port,
            "POST",
            "/api/tool",
            headers={"Content-Type": "application/json", "Cookie": cookie, "X-Sitaka-Token": server.token},
            body=json.dumps({"name": name, "arguments": arguments or {}}).encode("utf-8"),
        )
        return status, json.loads(raw)

    try:
        st_code, preview = call_tool(
            "setup_wizard_preview_mcp",
            {
                "mcps": ["sitaka-mcp"],
                "hosts": ["antigravity"],
                "install_skills": True,
                "include_shared_skills": True,
            },
        )
        assert st_code == 200
        assert preview["ok"] is True
        assert {item["host"] for item in preview["skills_preview"]} == {"antigravity", "shared"}

        st_code, applied = call_tool(
            "setup_wizard_apply_mcp",
            {
                "mcps": ["sitaka-mcp"],
                "hosts": ["antigravity"],
                "install_skills": True,
                "include_shared_skills": True,
            },
        )
        assert st_code == 200
        assert applied["ok"] is True
        assert {item["host"] for item in applied["skills_results"]} == {"antigravity", "shared"}
        assert (fake_home / ".gemini" / "config" / "mcp_config.json").is_file()
        assert (fake_home / ".gemini" / "config" / "skills" / "sitaka-academic-research-suite" / "SKILL.md").is_file()

        st_code, doc = call_tool("doctor")
        assert st_code == 200
        assert doc["total_providers"] == 25

        st_code, doi_res = call_tool("verify_doi", {"doi": "10.1038/nature12373", "include_citations": False})
        assert st_code == 200
        assert doi_res["status"] == "VERIFIED"
        assert doi_res["paper"]["title"] == "Sample Verified Paper"

        st_code, sc_res = call_tool("setup_wizard_create_shortcut")
        assert st_code == 200
        assert sc_res["ok"] is True
    finally:
        server.request_shutdown()
        thread.join(timeout=3)
        server.server_close()


def test_resolve_assets_root_falls_back_to_wheel_assets_dir(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    empty_repo = tmp_path / "site-packages-root"
    empty_repo.mkdir()
    bundled_assets = tmp_path / "pkg" / "_assets"
    (bundled_assets / "skills" / "sitaka-research").mkdir(parents=True)
    (bundled_assets / "SKILL.md").write_text("# Sitaka\n", encoding="utf-8")
    (bundled_assets / "skills" / "sitaka-research" / "SKILL.md").write_text("# Research\n", encoding="utf-8")

    monkeypatch.setattr(setup_core, "REPO_ROOT", empty_repo)
    monkeypatch.setattr(setup_core, "PACKAGE_ASSETS_DIR", bundled_assets)

    assert setup_core.resolve_assets_root() == bundled_assets

    fake_home = tmp_path / "home"
    fake_home.mkdir()
    monkeypatch.setattr(setup_core.Path, "home", lambda: fake_home)
    res = setup_core.install_skills_for_hosts(["antigravity"], dry_run=True)
    assert res["ok"] is True
    assert res["preview"][0]["host"] == "antigravity"


def test_wizard_bundle_renders_mendeley_login_card() -> None:
    source = (Path(__file__).resolve().parents[1] / "ui" / "setup-wizard" / "main.ts").read_text(encoding="utf-8")
    css = (Path(__file__).resolve().parents[1] / "ui" / "setup-wizard" / "styles.css").read_text(encoding="utf-8")
    assert "renderOpenAlexInline(m)" in source, "OpenAlex auth status and guide must render inline"
    assert "renderMendeleyInline()" in source, "Mendeley login must render inline inside the mendeley-mcp option"
    assert "renderMendeleyPanel" not in source, "Detached bottom Mendeley Login card must be removed"
    assert "option-expanded" not in source and "option-expanded" not in css, (
        "Needs Login / Auth must stay 1-column instead of toggling grid span"
    )
    assert 'data-mcp-group="needs_login"' in css, "CSS must stack Needs Login / Auth group in 1 column"
    assert "auth-inline" in source and "auth-inline" in css
    assert 'new Set(["openalex-mcp", "mendeley-mcp"])' in source, "openalex-mcp and mendeley-mcp must share the auth group"
    assert "Will install:" in source and "Installed:" in source, "Update banner must show installed and target versions"
    assert "—" not in source, "UI copy must not contain em dashes"

    bundle = (Path(setup_core.__file__).parent / "ui" / "setup_wizard.html").read_text(encoding="utf-8")
    assert "mendeley-login-card" in bundle
    assert "mendeley_auth_rel_home" in bundle
    assert "MENDELEY_CLIENT_SECRET" in bundle
    assert "btn-mendeley-check" in bundle
    for text in (source, bundle):
        assert "11 Sitaka command skills" not in text
        for marker in ("btn-mcp-select-ready", "btn-preview-uninstall", "btn-apply-uninstall", "Needs Login / Auth"):
            assert marker in text, marker


def test_wizard_state_exposes_current_version(tmp_path: Path) -> None:
    from sitaka_research import __version__

    state = setup_core.get_wizard_state(env_path=tmp_path / ".env")
    assert state["current_version"] == __version__


def test_session_cookie_tolerates_unrelated_localhost_cookies_with_brackets(tmp_path: Path) -> None:
    server = setup_gui.StandaloneWizardServer(env_path=tmp_path / ".env", auto_shutdown=False)
    thread = _start_server(server)
    try:
        cookie = _bootstrap_session(server)
        status, _, _ = _http_request(server.port, "GET", "/", headers={"Cookie": f"bad[key]=1; {cookie}"})
        assert status == 200

        status_bad, _, _ = _http_request(server.port, "GET", "/", headers={"Cookie": "bad[key]=1; sitaka_sid=wrong"})
        assert status_bad == 403
    finally:
        server.request_shutdown()
        thread.join(timeout=3)
        server.server_close()
