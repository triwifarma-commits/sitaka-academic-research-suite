"""Unit tests for lightweight GitHub Releases update checker."""

from __future__ import annotations

import asyncio
import json
import threading
import time
from pathlib import Path
from typing import Any

import httpx

from sitaka_research import cli, mcp_server, update_check


class _FakeResponse:
    def __init__(self, status_code: int, payload: Any) -> None:
        self.status_code = status_code
        self._payload = payload

    def json(self) -> Any:
        return self._payload


def test_newer_release_detected_and_cached(monkeypatch, tmp_path: Path) -> None:
    calls: list[str] = []
    cache = tmp_path / "update_check.json"

    def fake_get(url: str, **kwargs: Any) -> _FakeResponse:
        calls.append(url)
        return _FakeResponse(
            200,
            {
                "tag_name": "v1.3.0",
                "html_url": "https://github.com/triwifarma-commits/sitaka-academic-research-suite/releases/tag/v1.3.0",
                "published_at": "2026-12-25T00:00:00Z",
            },
        )

    monkeypatch.delenv("SITAKA_NO_UPDATE_CHECK", raising=False)
    monkeypatch.setattr(httpx, "get", fake_get)

    res1 = update_check.check_for_update(current_version="1.2.0", cache_path=cache, now=1000.0)
    assert res1 is not None
    assert res1["update_available"] is True
    assert res1["current_version"] == "1.2.0"
    assert res1["latest_version"] == "1.3.0"
    assert res1["source"] == "live"
    assert res1["upgrade_command"].endswith("/v1.3.0.zip")
    assert len(calls) == 1

    # Second call within 24h hits cache without network request.
    res2 = update_check.check_for_update(current_version="1.2.0", cache_path=cache, now=1000.0 + 3600.0)
    assert res2 is not None
    assert res2["source"] == "cache"
    assert res2["update_available"] is True
    assert len(calls) == 1

    # Call after 24h refreshes from network.
    res3 = update_check.check_for_update(current_version="1.2.0", cache_path=cache, now=1000.0 + 90000.0)
    assert res3 is not None
    assert res3["source"] == "live"
    assert len(calls) == 2


def test_same_or_older_release_not_available(monkeypatch, tmp_path: Path) -> None:
    cache = tmp_path / "update_check.json"

    def fake_get(url: str, **kwargs: Any) -> _FakeResponse:
        return _FakeResponse(
            200,
            {
                "tag_name": "v1.2.0",
                "html_url": "https://github.com/triwifarma-commits/sitaka-academic-research-suite/releases/tag/v1.2.0",
                "published_at": "2026-12-21T00:00:00Z",
            },
        )

    monkeypatch.delenv("SITAKA_NO_UPDATE_CHECK", raising=False)
    monkeypatch.setattr(httpx, "get", fake_get)

    res = update_check.check_for_update(current_version="1.2.0", cache_path=cache, now=2000.0)
    assert res is not None
    assert res["update_available"] is False


def test_offline_error_returns_none_and_backs_off(monkeypatch, tmp_path: Path) -> None:
    calls: list[str] = []
    cache = tmp_path / "update_check.json"

    def fake_get(url: str, **kwargs: Any) -> _FakeResponse:
        calls.append(url)
        raise httpx.ConnectTimeout("timed out")

    monkeypatch.delenv("SITAKA_NO_UPDATE_CHECK", raising=False)
    monkeypatch.setattr(httpx, "get", fake_get)

    assert update_check.check_for_update(current_version="1.2.0", cache_path=cache, now=5000.0) is None
    assert len(calls) == 1
    # Within 1-hour error backoff, do not retry network.
    assert update_check.check_for_update(current_version="1.2.0", cache_path=cache, now=5600.0) is None
    assert len(calls) == 1


def test_opt_out_env_disables_network_and_cache(monkeypatch, tmp_path: Path) -> None:
    cache = tmp_path / "update_check.json"

    def fail_get(url: str, **kwargs: Any) -> _FakeResponse:
        raise AssertionError("httpx.get should not be called when opted out")

    monkeypatch.setenv("SITAKA_NO_UPDATE_CHECK", "1")
    monkeypatch.setattr(httpx, "get", fail_get)

    assert update_check.check_for_update(current_version="1.2.0", cache_path=cache) is None
    assert not cache.exists()


def test_untrusted_release_url_rejected(monkeypatch, tmp_path: Path) -> None:
    cache = tmp_path / "update_check.json"

    def fake_get(url: str, **kwargs: Any) -> _FakeResponse:
        return _FakeResponse(
            200,
            {
                "tag_name": "v9.9.9",
                "html_url": "https://evil.example/releases/tag/v9.9.9",
                "published_at": "2026-12-25T00:00:00Z",
            },
        )

    monkeypatch.delenv("SITAKA_NO_UPDATE_CHECK", raising=False)
    monkeypatch.setattr(httpx, "get", fake_get)

    assert update_check.check_for_update(current_version="1.2.0", cache_path=cache, now=100.0) is None


def test_doctor_cli_and_mcp_include_update(monkeypatch, capsys) -> None:
    fake_update = {
        "current_version": "1.2.0",
        "latest_version": "1.3.0",
        "update_available": True,
        "release_url": "https://github.com/triwifarma-commits/sitaka-academic-research-suite/releases/tag/v1.3.0",
        "published_at": "2026-12-25T00:00:00Z",
        "upgrade_command": "uv tool install --force https://github.com/triwifarma-commits/sitaka-academic-research-suite/archive/refs/tags/v1.3.0.zip",
        "source": "cache",
    }
    monkeypatch.setattr(cli, "check_for_update", lambda: fake_update)
    monkeypatch.setattr(mcp_server, "check_for_update", lambda: fake_update)

    assert cli.cmd_doctor(as_json=True) == 0
    cli_payload = json.loads(capsys.readouterr().out)
    assert cli_payload["update"]["latest_version"] == "1.3.0"

    mcp_payload = mcp_server._doctor_payload()
    assert mcp_payload["update"]["update_available"] is True


_RELEASE = {
    "latest_version": "1.3.0",
    "release_url": "https://github.com/triwifarma-commits/sitaka-academic-research-suite/releases/tag/v1.3.0",
    "published_at": "2026-12-25T00:00:00Z",
}


def test_known_release_survives_failed_refresh(monkeypatch, tmp_path: Path) -> None:
    cache = tmp_path / "update_check.json"
    cache.write_text(json.dumps({**_RELEASE, "checked_at": 0, "error": False}), encoding="utf-8")
    calls: list[str] = []

    def offline(url: str, **kwargs: Any) -> _FakeResponse:
        calls.append(url)
        raise httpx.ConnectError("offline")

    monkeypatch.delenv("SITAKA_NO_UPDATE_CHECK", raising=False)
    monkeypatch.setattr(httpx, "get", offline)

    for now in (100000.0, 100600.0):
        res = update_check.check_for_update(current_version="1.2.0", cache_path=cache, now=now)
        assert res is not None and res["update_available"] is True
    assert len(calls) == 1


def test_slow_server_cannot_exceed_total_timeout(monkeypatch, tmp_path: Path) -> None:
    release = threading.Event()

    def slow_get(url: str, **kwargs: Any) -> _FakeResponse:
        release.wait(10)
        return _FakeResponse(500, None)

    monkeypatch.delenv("SITAKA_NO_UPDATE_CHECK", raising=False)
    monkeypatch.setattr(httpx, "get", slow_get)
    started = time.monotonic()
    try:
        assert update_check.check_for_update(cache_path=tmp_path / "c.json", timeout=0.1) is None
    finally:
        release.set()
    assert time.monotonic() - started < 5


def test_unwritable_cache_does_not_repeat_requests(monkeypatch, tmp_path: Path) -> None:
    calls: list[str] = []
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")

    def offline(url: str, **kwargs: Any) -> _FakeResponse:
        calls.append(url)
        raise httpx.ConnectError("offline")

    monkeypatch.delenv("SITAKA_NO_UPDATE_CHECK", raising=False)
    monkeypatch.setattr(httpx, "get", offline)
    monkeypatch.setattr(update_check, "_unwritable_cache", {})
    for _ in range(3):
        assert update_check.check_for_update(cache_path=blocker / "c.json", now=1000.0) is None
    assert len(calls) == 1


def test_doctor_prints_upgrade_command_on_one_line(monkeypatch, capsys) -> None:
    from rich.console import Console

    command = update_check._build_upgrade_command("1.3.0")
    monkeypatch.setenv("COLUMNS", "80")
    monkeypatch.setattr(cli, "console", Console(width=80))
    monkeypatch.setattr(
        cli,
        "check_for_update",
        lambda: {**_RELEASE, "current_version": "1.2.0", "update_available": True, "upgrade_command": command},
    )
    assert cli.cmd_doctor() == 0
    out = capsys.readouterr().out
    assert command in out
    assert _RELEASE["release_url"] in out


def test_mcp_checks_for_updates_off_the_event_loop(monkeypatch) -> None:
    threads: list[bool] = []

    def record() -> None:
        threads.append(threading.current_thread() is threading.main_thread())

    monkeypatch.setattr(mcp_server, "check_for_update", record)
    server = mcp_server.SitakaMCPServer()
    for method, params in (
        ("tools/call", {"name": "doctor", "arguments": {}}),
        ("resources/read", {"uri": "sitaka://config/status"}),
    ):
        threads.clear()
        response = asyncio.run(server.handle_message({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}))
        assert "result" in response
        assert threads[0] is False
