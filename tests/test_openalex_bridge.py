from __future__ import annotations

import asyncio
import base64
import hashlib
import io
import json
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

import httpx
import pytest

from sitaka_research import cli
from sitaka_research.openalex_bridge import (
    JSONRPC_AUTH_REQUIRED_CODE,
    OPENALEX_MCP_URL_DEFAULT,
    OpenAlexAuthRequiredError,
    OpenAlexBridge,
    OpenAlexBridgeError,
    _LoopbackCallbackServer,
    _make_pkce_pair,
    check_openalex_bridge_auth_status,
    clear_tokens,
    get_openalex_bridge_status,
    load_tokens,
    login_openalex_bridge,
    resolve_openalex_mcp_url,
    save_tokens,
)


def test_resolve_openalex_mcp_url_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENALEX_MCP_URL", raising=False)
    assert resolve_openalex_mcp_url() == OPENALEX_MCP_URL_DEFAULT
    assert resolve_openalex_mcp_url("https://mcp.openalex.org/mcp/") == "https://mcp.openalex.org/mcp"

    for bad in (
        "http://mcp.openalex.org/mcp",
        "https://user:pass@mcp.openalex.org/mcp",
        "https://mcp.openalex.org/mcp?foo=bar",
        "https://mcp.openalex.org/mcp#frag",
        "https://mcp.openalex.org/mcp\n",
        "https://mcp.openalex.org/m cp",
        "not-a-url",
    ):
        with pytest.raises(ValueError):
            resolve_openalex_mcp_url(bad)


def test_token_store_and_redacted_status(tmp_path: Path) -> None:
    token_file = tmp_path / "openalex_oauth.json"
    assert check_openalex_bridge_auth_status(token_file) is False

    status_before = get_openalex_bridge_status(token_file)
    assert status_before["authenticated"] is False
    assert status_before["has_access_token"] is False

    save_tokens(
        {
            "endpoint": OPENALEX_MCP_URL_DEFAULT,
            "client_id": "client_abc",
            "access_token": "secret_access_tok_12345",
            "refresh_token": "secret_refresh_tok_67890",
            "expires_at": time.time() + 1800,
            "scope": "openalex:query",
        },
        token_file,
    )
    assert check_openalex_bridge_auth_status(token_file) is True
    loaded = load_tokens(token_file)
    assert loaded is not None
    assert loaded["client_id"] == "client_abc"

    status_after = get_openalex_bridge_status(token_file)
    assert status_after["authenticated"] is True
    assert status_after["has_access_token"] is True
    assert status_after["has_refresh_token"] is True
    assert status_after["expired"] is False
    dumped = json.dumps(status_after)
    assert "secret_access_tok_12345" not in dumped
    assert "secret_refresh_tok_67890" not in dumped

    assert clear_tokens(token_file) is True
    assert clear_tokens(token_file) is False
    assert check_openalex_bridge_auth_status(token_file) is False


def test_pkce_s256_pair() -> None:
    verifier, challenge = _make_pkce_pair()
    assert 43 <= len(verifier) <= 128
    expected = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    assert challenge == expected


def test_loopback_callback_validates_state_and_issuer() -> None:
    srv = _LoopbackCallbackServer("expected-state-123", expected_issuer="https://mcp.openalex.org")
    srv.start()
    try:
        base = srv.redirect_uri
        # Wrong state -> 400 and does not finish
        with pytest.raises(urllib.error.HTTPError) as exc_state:
            urllib.request.urlopen(f"{base}?code=bad&state=wrong-state", timeout=5)
        assert exc_state.value.code == 400

        # Wrong issuer -> 400 and does not finish
        with pytest.raises(urllib.error.HTTPError) as exc_iss:
            urllib.request.urlopen(
                f"{base}?code=bad&state=expected-state-123&iss=https://evil.example",
                timeout=5,
            )
        assert exc_iss.value.code == 400

        # Valid callback -> 200 and returns code
        with urllib.request.urlopen(
            f"{base}?code=good-auth-code&state=expected-state-123&iss=https://mcp.openalex.org",
            timeout=5,
        ) as resp:
            assert resp.status == 200
        assert srv.wait(timeout=2.0) == "good-auth-code"
    finally:
        srv.close()


def test_login_openalex_bridge_end_to_end_mocked(tmp_path: Path) -> None:
    token_file = tmp_path / "openalex_oauth.json"
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/.well-known/oauth-protected-resource/mcp"):
            return httpx.Response(
                200,
                json={
                    "resource": "https://mcp.openalex.org/mcp",
                    "authorization_servers": ["https://mcp.openalex.org"],
                    "scopes_supported": ["openalex:query"],
                },
            )
        if url.endswith("/.well-known/oauth-authorization-server"):
            return httpx.Response(
                200,
                json={
                    "issuer": "https://mcp.openalex.org",
                    "authorization_endpoint": "https://mcp.openalex.org/authorize",
                    "token_endpoint": "https://mcp.openalex.org/oauth/token",
                    "registration_endpoint": "https://mcp.openalex.org/oauth/register",
                },
            )
        if url.endswith("/oauth/register"):
            body = json.loads(request.content.decode("utf-8"))
            captured["register"] = body
            return httpx.Response(201, json={"client_id": "dyn_client_1"})
        if url.endswith("/oauth/token"):
            form = urllib.parse.parse_qs(request.content.decode("utf-8"))
            captured["token_form"] = {k: v[0] for k, v in form.items()}
            return httpx.Response(
                200,
                json={
                    "access_token": "fresh_access_abc",
                    "refresh_token": "fresh_refresh_xyz",
                    "token_type": "Bearer",
                    "expires_in": 3600,
                    "scope": "openalex:query",
                },
            )
        return httpx.Response(404)

    def simulate_browser(authorize_url: str) -> None:
        parsed = urllib.parse.urlsplit(authorize_url)
        q = urllib.parse.parse_qs(parsed.query)
        captured["auth_query"] = {k: v[0] for k, v in q.items()}
        redirect_uri = q["redirect_uri"][0]
        state = q["state"][0]

        def _hit() -> None:
            urllib.request.urlopen(
                f"{redirect_uri}?code=code_999&state={urllib.parse.quote(state)}&iss=https://mcp.openalex.org",
                timeout=5,
            ).read()

        threading.Thread(target=_hit, daemon=True).start()

    with httpx.Client(transport=httpx.MockTransport(handler)) as mock_client:
        status = login_openalex_bridge(
            token_path=token_file,
            open_browser=False,
            timeout=10,
            http_client=mock_client,
            on_authorize_url=simulate_browser,
        )

    assert status["authenticated"] is True
    assert status["has_access_token"] is True
    assert status["has_refresh_token"] is True

    reg = captured["register"]
    assert isinstance(reg, dict)
    assert reg["token_endpoint_auth_method"] == "none"
    assert reg["redirect_uris"][0].startswith("http://127.0.0.1:")

    auth_q = captured["auth_query"]
    assert isinstance(auth_q, dict)
    assert auth_q["code_challenge_method"] == "S256"
    assert auth_q["resource"] == "https://mcp.openalex.org/mcp"

    tok_form = captured["token_form"]
    assert isinstance(tok_form, dict)
    assert tok_form["grant_type"] == "authorization_code"
    assert tok_form["code"] == "code_999"
    assert tok_form["resource"] == "https://mcp.openalex.org/mcp"
    # Verify PKCE challenge matches verifier sent to token endpoint
    verifier = tok_form["code_verifier"]
    expected_chal = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    )
    assert auth_q["code_challenge"] == expected_chal


def test_stdio_bridge_post_only_json_and_sse_and_refresh(tmp_path: Path) -> None:
    token_file = tmp_path / "openalex_oauth.json"
    save_tokens(
        {
            "endpoint": OPENALEX_MCP_URL_DEFAULT,
            "resource": OPENALEX_MCP_URL_DEFAULT,
            "token_endpoint": "https://mcp.openalex.org/oauth/token",
            "client_id": "dyn_client_1",
            "access_token": "stale_token_1",
            "refresh_token": "refresh_tok_1",
            "expires_at": time.time() + 3600,
        },
        token_file,
    )

    seen_requests: list[tuple[str, str, dict[str, str]]] = []
    refresh_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal refresh_calls
        seen_requests.append((request.method, str(request.url), dict(request.headers)))
        if str(request.url).endswith("/oauth/token"):
            refresh_calls += 1
            return httpx.Response(
                200,
                json={
                    "access_token": "refreshed_token_2",
                    "refresh_token": "refresh_tok_2",
                    "expires_in": 3600,
                },
            )

        assert request.method == "POST", f"Bridge must NEVER send {request.method}"
        payload = json.loads(request.content.decode("utf-8"))
        method = payload.get("method")

        if request.headers.get("authorization") == "Bearer stale_token_1" and method == "tools/list":
            # Force a reactive 401 refresh path on tools/list
            return httpx.Response(401, content=b"")

        if method == "initialize":
            return httpx.Response(
                200,
                headers={"Mcp-Session-Id": "sess-42"},
                json={
                    "jsonrpc": "2.0",
                    "id": payload["id"],
                    "result": {
                        "protocolVersion": "2025-03-26",
                        "capabilities": {"tools": {}},
                        "serverInfo": {"name": "openalex", "version": "0.5.0"},
                    },
                },
            )
        if method == "notifications/initialized":
            return httpx.Response(202, content=b"")
        if method == "tools/list":
            return httpx.Response(
                200,
                json={
                    "jsonrpc": "2.0",
                    "id": payload["id"],
                    "result": {"tools": [{"name": "search_works"}]},
                },
            )
        if method == "tools/call":
            sse_body = (
                "event: message\n"
                + "data: "
                + json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": payload["id"],
                        "result": {"content": [{"type": "text", "text": "ok-from-sse"}]},
                    }
                )
                + "\n\n"
            )
            return httpx.Response(
                200,
                headers={"content-type": "text/event-stream"},
                text=sse_body,
            )
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": payload.get("id"), "result": {}})

    in_lines = "\n".join(
        [
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}}),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
            json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "search_works"}}),
        ]
    ) + "\n"

    async def _run() -> str:
        out_buf = io.StringIO()
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as async_client:
            bridge = OpenAlexBridge(token_path=token_file, http_client=async_client)
            rc = await bridge.serve_stdio_async(io.StringIO(in_lines), out_buf, isolate_stdout=False)
            assert rc == 0
        return out_buf.getvalue()

    raw_out = asyncio.run(_run())
    responses = [json.loads(line) for line in raw_out.splitlines() if line.strip()]
    by_id = {r["id"]: r for r in responses}
    assert set(by_id.keys()) == {1, 2, 3}
    assert by_id[1]["result"]["serverInfo"]["name"] == "openalex"
    assert by_id[2]["result"]["tools"] == [{"name": "search_works"}]
    assert by_id[3]["result"]["content"][0]["text"] == "ok-from-sse"

    # Strict POST-only invariant: zero GET requests anywhere
    assert all(m == "POST" for m, _, _ in seen_requests)
    assert refresh_calls == 1

    # Verify protocol version & session ID propagation on post-init calls
    mcp_calls = [(u, h) for m, u, h in seen_requests if u.endswith("/mcp")]
    assert "mcp-protocol-version" not in mcp_calls[0][1]
    assert mcp_calls[-1][1].get("mcp-protocol-version") == "2025-03-26"
    assert mcp_calls[-1][1].get("mcp-session-id") == "sess-42"

    # Verify refreshed tokens were persisted
    saved = load_tokens(token_file)
    assert saved is not None
    assert saved["access_token"] == "refreshed_token_2"
    assert saved["refresh_token"] == "refresh_tok_2"


def test_stdio_bridge_unauthenticated_returns_jsonrpc_error(tmp_path: Path) -> None:
    token_file = tmp_path / "missing_oauth.json"
    in_lines = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}) + "\n"

    async def _run() -> str:
        out_buf = io.StringIO()
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda req: httpx.Response(500))) as async_client:
            bridge = OpenAlexBridge(token_path=token_file, http_client=async_client)
            rc = await bridge.serve_stdio_async(io.StringIO(in_lines), out_buf, isolate_stdout=False)
            assert rc == 0
        return out_buf.getvalue()

    responses = [json.loads(line) for line in asyncio.run(_run()).splitlines() if line.strip()]
    assert len(responses) == 1
    assert responses[0]["id"] == 1
    assert responses[0]["error"]["code"] == JSONRPC_AUTH_REQUIRED_CODE
    assert "openalex-bridge login" in responses[0]["error"]["message"]


def test_cli_openalex_bridge_status_and_logout(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    token_file = tmp_path / "openalex_oauth.json"
    rc_unauth = cli.main(["openalex-bridge", "status", "--token-file", str(token_file), "--json"])
    assert rc_unauth == 1
    out_unauth = json.loads(capsys.readouterr().out)
    assert out_unauth["authenticated"] is False

    save_tokens({"access_token": "tok_xyz", "refresh_token": "ref_xyz", "expires_at": time.time() + 1000}, token_file)
    rc_auth = cli.main(["openalex-bridge", "status", "--token-file", str(token_file), "--json"])
    assert rc_auth == 0
    out_auth = json.loads(capsys.readouterr().out)
    assert out_auth["authenticated"] is True
    assert "tok_xyz" not in json.dumps(out_auth)

    rc_logout = cli.main(["openalex-bridge", "logout", "--token-file", str(token_file), "--json"])
    assert rc_logout == 0
    out_logout = json.loads(capsys.readouterr().out)
    assert out_logout["removed"] is True
    assert not token_file.exists()


def test_callback_server_validates_state_and_issuer_before_error() -> None:
    srv = _LoopbackCallbackServer("expected-state-123", expected_issuer="https://mcp.openalex.org")
    srv.start()
    try:
        # Forged error callback with wrong state must NOT terminate wait
        bad_state = httpx.get(f"{srv.redirect_uri}?error=access_denied&state=wrong-state", timeout=5.0)
        assert bad_state.status_code == 400
        assert not srv._event.is_set()
        assert srv.error is None

        # Forged error callback with wrong issuer must NOT terminate wait
        bad_iss = httpx.get(
            f"{srv.redirect_uri}?error=access_denied&state=expected-state-123&iss=https://evil.example",
            timeout=5.0,
        )
        assert bad_iss.status_code == 400
        assert not srv._event.is_set()
        assert srv.error is None

        # Valid error callback with matching state & issuer completes with authorization error
        good_err = httpx.get(
            f"{srv.redirect_uri}?error=access_denied&state=expected-state-123&iss=https://mcp.openalex.org",
            timeout=5.0,
        )
        assert good_err.status_code == 400
        assert srv._event.is_set()
        with pytest.raises(OpenAlexBridgeError, match="access_denied"):
            srv.wait(timeout=1.0)
    finally:
        srv.close()


def test_access_only_token_usable_until_exact_expiry(tmp_path: Path) -> None:
    token_file = tmp_path / "openalex_oauth.json"
    # Expires in 30s (within 60s skew), but has NO refresh_token -> must still be usable
    save_tokens(
        {
            "endpoint": "https://mcp.openalex.org/mcp",
            "access_token": "access_only_tok",
            "refresh_token": None,
            "expires_at": time.time() + 30.0,
        },
        token_file,
    )

    async def _run() -> str:
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda req: httpx.Response(500))) as client:
            bridge = OpenAlexBridge(token_path=token_file, http_client=client)
            return await bridge._ensure_valid_access_token(client, force_refresh=False)

    assert asyncio.run(_run()) == "access_only_tok"


def test_refresh_invalid_json_and_save_error_return_jsonrpc_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    token_file = tmp_path / "openalex_oauth.json"
    save_tokens(
        {
            "endpoint": "https://mcp.openalex.org/mcp",
            "token_endpoint": "https://mcp.openalex.org/oauth/token",
            "client_id": "cid-1",
            "access_token": "expired_tok",
            "refresh_token": "ref_tok",
            "expires_at": time.time() - 10.0,
        },
        token_file,
    )

    # Case 1: invalid JSON from token endpoint -> JSON-RPC error, no crash
    async def _run_bad_json() -> list[dict]:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(lambda req: httpx.Response(200, text="not-json"))
        ) as client:
            bridge = OpenAlexBridge(token_path=token_file, http_client=client)
            return await bridge.forward_message({"jsonrpc": "2.0", "id": 10, "method": "initialize"}, client)

    resp_bad = asyncio.run(_run_bad_json())
    assert len(resp_bad) == 1
    assert resp_bad[0]["id"] == 10
    assert "error" in resp_bad[0]
    assert "invalid JSON" in resp_bad[0]["error"]["message"]

    # Case 2: OSError while saving refreshed token -> JSON-RPC error, existing file intact
    import sitaka_research.openalex_bridge as oa_mod

    monkeypatch.setattr(oa_mod, "_write_tokens_atomic", lambda data, path: (_ for _ in ()).throw(OSError("disk full")))

    async def _run_save_fail() -> list[dict]:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda req: httpx.Response(200, json={"access_token": "new_tok", "expires_in": 3600})
            )
        ) as client:
            bridge = OpenAlexBridge(token_path=token_file, http_client=client)
            return await bridge.forward_message({"jsonrpc": "2.0", "id": 11, "method": "initialize"}, client)

    resp_fail = asyncio.run(_run_save_fail())
    assert len(resp_fail) == 1
    assert resp_fail[0]["id"] == 11
    assert "error" in resp_fail[0]
    assert load_tokens(token_file)["access_token"] == "expired_tok"


def test_refresh_does_not_overwrite_logout_or_newer_login(tmp_path: Path) -> None:
    token_file = tmp_path / "openalex_oauth.json"
    save_tokens(
        {
            "endpoint": "https://mcp.openalex.org/mcp",
            "token_endpoint": "https://mcp.openalex.org/oauth/token",
            "client_id": "cid-1",
            "access_token": "old_tok",
            "refresh_token": "old_ref",
            "expires_at": time.time() - 10.0,
        },
        token_file,
    )

    # Scenario A: logout deletes file while refresh POST is in-flight
    def handler_logout(request: httpx.Request) -> httpx.Response:
        clear_tokens(token_file)
        return httpx.Response(200, json={"access_token": "stale_refreshed", "expires_in": 3600})

    async def _run_logout_race() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler_logout)) as client:
            bridge = OpenAlexBridge(token_path=token_file, http_client=client)
            with pytest.raises(OpenAlexAuthRequiredError, match="cleared"):
                await bridge._ensure_valid_access_token(client)

    asyncio.run(_run_logout_race())
    assert not token_file.exists()

    # Scenario B: newer login writes higher generation while refresh POST is in-flight
    save_tokens(
        {
            "endpoint": "https://mcp.openalex.org/mcp",
            "token_endpoint": "https://mcp.openalex.org/oauth/token",
            "client_id": "cid-1",
            "access_token": "old_tok",
            "refresh_token": "old_ref",
            "expires_at": time.time() - 10.0,
        },
        token_file,
    )

    def handler_newer_login(request: httpx.Request) -> httpx.Response:
        save_tokens(
            {
                "endpoint": "https://mcp.openalex.org/mcp",
                "token_endpoint": "https://mcp.openalex.org/oauth/token",
                "client_id": "cid-2",
                "access_token": "brand_new_login_tok",
                "refresh_token": "brand_new_ref",
                "expires_at": time.time() + 3600.0,
            },
            token_file,
        )
        return httpx.Response(200, json={"access_token": "stale_refreshed", "expires_in": 3600})

    async def _run_login_race() -> str:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler_newer_login)) as client:
            bridge = OpenAlexBridge(token_path=token_file, http_client=client)
            return await bridge._ensure_valid_access_token(client)

    got = asyncio.run(_run_login_race())
    assert got == "brand_new_login_tok"
    assert load_tokens(token_file)["access_token"] == "brand_new_login_tok"


def test_concurrent_401_coalesces_single_refresh_and_invalidates_cache(tmp_path: Path) -> None:
    token_file = tmp_path / "openalex_oauth.json"
    save_tokens(
        {
            "endpoint": "https://mcp.openalex.org/mcp",
            "token_endpoint": "https://mcp.openalex.org/oauth/token",
            "client_id": "cid-1",
            "access_token": "tok_A",
            "refresh_token": "ref_A",
            "expires_at": time.time() + 3600.0,
        },
        token_file,
    )

    refresh_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal refresh_calls
        if str(request.url).endswith("/oauth/token"):
            refresh_calls += 1
            return httpx.Response(200, json={"access_token": "tok_B", "refresh_token": "ref_B", "expires_in": 3600})
        if request.headers.get("authorization") == "Bearer tok_A":
            return httpx.Response(401, content=b"")
        payload = json.loads(request.content.decode("utf-8"))
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": payload["id"], "result": {"ok": True}})

    async def _run() -> tuple[list[dict], list[dict], OpenAlexBridge]:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            bridge = OpenAlexBridge(token_path=token_file, http_client=client)
            r1, r2 = await asyncio.gather(
                bridge.forward_message({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, client),
                bridge.forward_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, client),
            )
            return r1, r2, bridge

    r1, r2, bridge = asyncio.run(_run())
    assert r1[0]["result"] == {"ok": True}
    assert r2[0]["result"] == {"ok": True}
    assert refresh_calls == 1

    # Single refresh must leave cache invalidated so subsequent calls reload from disk
    async def _run_single_refresh() -> OpenAlexBridge:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            b = OpenAlexBridge(token_path=token_file, http_client=client)
            await b._ensure_valid_access_token(client, force_refresh=True)
            return b

    single_bridge = asyncio.run(_run_single_refresh())
    assert single_bridge._cached_tokens is None
    assert single_bridge._cached_mtime_ns is None


def test_late_cancellation_does_not_suppress_reused_request_id(tmp_path: Path) -> None:
    token_file = tmp_path / "openalex_oauth.json"
    save_tokens(
        {
            "endpoint": "https://mcp.openalex.org/mcp",
            "access_token": "valid_tok",
            "expires_at": time.time() + 3600.0,
        },
        token_file,
    )

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content.decode("utf-8"))
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": payload["id"], "result": {"echo": payload["id"]}})

    in_lines = "\n".join(
        [
            # Late cancellation for inactive id 7
            json.dumps({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 7}}),
            # Subsequent request reusing id 7 must still receive its response
            json.dumps({"jsonrpc": "2.0", "id": 7, "method": "tools/list"}),
        ]
    ) + "\n"

    async def _run() -> str:
        out_buf = io.StringIO()
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            bridge = OpenAlexBridge(token_path=token_file, http_client=client)
            await bridge.serve_stdio_async(io.StringIO(in_lines), out_buf, isolate_stdout=False)
        return out_buf.getvalue()

    responses = [json.loads(line) for line in asyncio.run(_run()).splitlines() if line.strip()]
    assert len(responses) == 1
    assert responses[0]["id"] == 7
    assert responses[0]["result"] == {"echo": 7}


def test_cli_login_no_browser_json_prints_url_to_stderr_and_handles_http_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    token_file = tmp_path / "openalex_oauth.json"

    def fake_login(**kwargs):
        kwargs["on_authorize_url"]("https://mcp.openalex.org/authorize?state=abc")
        return {"authenticated": True, "token_path": str(token_file)}

    monkeypatch.setattr(cli, "login_openalex_bridge", fake_login)
    rc = cli.main(["openalex-bridge", "login", "--no-browser", "--json", "--token-file", str(token_file)])
    assert rc == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out)["authenticated"] is True
    assert "https://mcp.openalex.org/authorize?state=abc" in captured.err

    # Transport error normalized to OpenAlexBridgeError -> JSON error output, no traceback
    monkeypatch.setattr(
        cli,
        "login_openalex_bridge",
        lambda **kwargs: (_ for _ in ()).throw(OpenAlexBridgeError("network timeout")),
    )
    rc_err = cli.main(["openalex-bridge", "login", "--no-browser", "--json", "--token-file", str(token_file)])
    assert rc_err == 1
    err_captured = capsys.readouterr()
    assert "network timeout" in json.loads(err_captured.out)["error"]


def test_cli_logout_succeeds_even_with_invalid_openalex_mcp_url(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    token_file = tmp_path / "openalex_oauth.json"
    save_tokens({"access_token": "tok_to_remove", "expires_at": time.time() + 3600.0}, token_file)
    monkeypatch.setenv("SITAKA_OPENALEX_OAUTH_PATH", str(token_file))
    monkeypatch.setenv("OPENALEX_MCP_URL", "http://invalid-non-https.example/mcp")

    rc = cli.main(["openalex-bridge", "logout", "--json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload == {"removed": True, "token_path": str(token_file)}
    assert not token_file.exists()
