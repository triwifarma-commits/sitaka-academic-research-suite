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
    OpenAlexBridge,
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
