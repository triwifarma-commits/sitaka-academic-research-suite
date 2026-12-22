"""POST-only async MCP stdio bridge and OAuth 2.1 PKCE helper for OpenAlex MCP.

Workaround for ourresearch/openalex-mcp-server#3: OpenAlex's hosted Streamable HTTP
endpoint (https://mcp.openalex.org/mcp) currently returns HTTP 200 OK with an
immediately-closed empty SSE stream on GET /mcp instead of 405 Method Not Allowed,
causing Go MCP SDK clients (such as Google Antigravity) to abort after 5 retries.

This module bridges standard newline-delimited JSON-RPC 2.0 over stdio exclusively to
HTTP POST requests against https://mcp.openalex.org/mcp (never issuing GET /mcp),
with standard OAuth 2.1 PKCE + Dynamic Client Registration and automatic token refresh.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import hashlib
import hmac
import html
import json
import os
import secrets
import sys
import threading
import time
import urllib.parse
import webbrowser
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Optional, TextIO

import httpx

from .config import redact_secrets
from .providers.http import build_user_agent

OPENALEX_MCP_URL_DEFAULT = "https://mcp.openalex.org/mcp"
OPENALEX_OAUTH_SCOPE_DEFAULT = "openalex:query"
OPENALEX_CLIENT_NAME = "Sitaka OpenAlex MCP Bridge"
DEFAULT_PROTOCOL_VERSION = "2025-03-26"
TOKEN_REFRESH_SKEW_SECONDS = 60.0
DEFAULT_LOGIN_TIMEOUT_SECONDS = 300
DEFAULT_REQUEST_TIMEOUT_SECONDS = 60.0
MAX_CONCURRENT_REQUESTS = 8

JSONRPC_AUTH_REQUIRED_CODE = -32001
JSONRPC_UPSTREAM_ERROR_CODE = -32002


class OpenAlexBridgeError(RuntimeError):
    """Base error raised by the OpenAlex MCP bridge."""


class OpenAlexAuthRequiredError(OpenAlexBridgeError):
    """Raised when no valid OpenAlex OAuth token is available or refresh failed."""


def default_token_path() -> Path:
    """Return default path for the bridge's private OAuth 2.1 token file."""
    override = os.environ.get("SITAKA_OPENALEX_OAUTH_PATH", "").strip()
    if override:
        return Path(override).expanduser()
    return Path.home() / ".sitaka" / "openalex_oauth.json"


def _validate_https_url(raw: str, *, label: str) -> str:
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in raw):
        raise ValueError(f"{label} must not contain control characters.")
    cleaned = raw.strip()
    if not cleaned:
        raise ValueError(f"{label} must not be empty.")
    if any(ch.isspace() for ch in cleaned):
        raise ValueError(f"{label} must not contain whitespace.")
    parsed = urllib.parse.urlsplit(cleaned)
    if parsed.scheme.lower() != "https":
        raise ValueError(f"{label} must use https:// (got {parsed.scheme!r}).")
    if not parsed.hostname:
        raise ValueError(f"{label} must include a hostname.")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError(f"{label} must not contain embedded credentials.")
    if parsed.query or parsed.fragment:
        raise ValueError(f"{label} must not contain query parameters or fragments.")
    normalized_path = parsed.path.rstrip("/")
    return urllib.parse.urlunsplit(("https", parsed.netloc, normalized_path, "", ""))


def resolve_openalex_mcp_url(raw: Optional[str] = None) -> str:
    """Resolve and validate the OpenAlex Remote MCP endpoint URL (HTTPS only)."""
    raw_value = raw if raw is not None else os.environ.get("OPENALEX_MCP_URL", "")
    if not raw_value or not raw_value.strip():
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in raw_value):
            raise ValueError("OpenAlex MCP URL must not contain control characters.")
        return OPENALEX_MCP_URL_DEFAULT
    return _validate_https_url(raw_value, label="OpenAlex MCP URL")


def _origin_of(url: str) -> str:
    parsed = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, "", "", ""))


def _make_pkce_pair() -> tuple[str, str]:
    """Generate RFC 7636 PKCE (code_verifier, S256 code_challenge)."""
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def load_tokens(token_path: Optional[Path] = None) -> Optional[dict[str, Any]]:
    """Load saved OpenAlex OAuth tokens from disk, returning None if absent or invalid."""
    path = token_path or default_token_path()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return raw if isinstance(raw, dict) else None


def _token_generation(data: Optional[dict[str, Any]]) -> int:
    """Return the monotonic generation integer stored in a token dict (default 0)."""
    if not isinstance(data, dict):
        return 0
    raw = data.get("token_generation")
    return raw if isinstance(raw, int) and not isinstance(raw, bool) and raw >= 0 else 0


@contextlib.contextmanager
def _token_file_lock(token_path: Path):
    """Acquire an advisory cross-process file lock for token persistence."""
    token_path.parent.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        with contextlib.suppress(OSError):
            os.chmod(token_path.parent, 0o700)
    lock_path = token_path.parent / f".{token_path.name}.lock"
    with open(lock_path, "a+b") as lock_file:
        if os.name == "nt":
            import msvcrt

            lock_file.seek(0, os.SEEK_END)
            if lock_file.tell() == 0:
                lock_file.write(b"\0")
                lock_file.flush()
            lock_file.seek(0)
            msvcrt.locking(lock_file.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                lock_file.seek(0)
                with contextlib.suppress(OSError):
                    msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                with contextlib.suppress(OSError):
                    fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def _write_tokens_atomic(data: dict[str, Any], path: Path) -> Path:
    """Atomically write token JSON to disk without acquiring the cross-process lock."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        with contextlib.suppress(OSError):
            os.chmod(path.parent, 0o700)

    tmp_path = path.parent / f".{path.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp"
    payload = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    try:
        fd = os.open(tmp_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        if os.name != "nt":
            with contextlib.suppress(OSError):
                os.chmod(tmp_path, 0o600)
        os.replace(tmp_path, path)
    finally:
        with contextlib.suppress(OSError):
            if tmp_path.exists():
                tmp_path.unlink()
    return path


def save_tokens(data: dict[str, Any], token_path: Optional[Path] = None) -> Path:
    """Atomically save OAuth tokens with cross-process locking and monotonic generation."""
    path = token_path or default_token_path()
    with _token_file_lock(path):
        existing = load_tokens(path)
        to_write = dict(data)
        to_write["token_generation"] = max(_token_generation(existing), _token_generation(to_write)) + 1
        return _write_tokens_atomic(to_write, path)


def clear_tokens(token_path: Optional[Path] = None) -> bool:
    """Delete saved OAuth tokens if present. Returns True if a file was removed."""
    path = token_path or default_token_path()
    with _token_file_lock(path):
        try:
            path.unlink()
            return True
        except FileNotFoundError:
            return False


def check_openalex_bridge_auth_status(token_path: Optional[Path] = None) -> bool:
    """Report whether OpenAlex bridge OAuth credentials exist locally, without network or secret exposure."""
    data = load_tokens(token_path)
    if not data:
        return False
    return bool(str(data.get("access_token") or "").strip() or str(data.get("refresh_token") or "").strip())


def get_openalex_bridge_status(
    token_path: Optional[Path] = None,
    endpoint: Optional[str] = None,
) -> dict[str, Any]:
    """Return redacted authentication diagnostics for the OpenAlex MCP bridge."""
    path = token_path or default_token_path()
    resolved_endpoint = resolve_openalex_mcp_url(endpoint)
    data = load_tokens(path)
    if not data:
        return {
            "authenticated": False,
            "endpoint": resolved_endpoint,
            "token_path": str(path),
            "has_access_token": False,
            "has_refresh_token": False,
            "client_id_present": False,
            "expires_at": None,
            "expires_at_iso": None,
            "expired": None,
            "scope": None,
        }

    has_access = bool(str(data.get("access_token") or "").strip())
    has_refresh = bool(str(data.get("refresh_token") or "").strip())
    raw_exp = data.get("expires_at")
    expires_at = float(raw_exp) if isinstance(raw_exp, (int, float)) else None
    expires_at_iso = (
        datetime.fromtimestamp(expires_at, tz=timezone.utc).isoformat()
        if expires_at is not None
        else None
    )
    expired = (time.time() >= expires_at) if expires_at is not None else None
    return {
        "authenticated": has_access or has_refresh,
        "endpoint": str(data.get("endpoint") or resolved_endpoint),
        "token_path": str(path),
        "has_access_token": has_access,
        "has_refresh_token": has_refresh,
        "client_id_present": bool(str(data.get("client_id") or "").strip()),
        "expires_at": expires_at,
        "expires_at_iso": expires_at_iso,
        "expired": expired,
        "scope": str(data.get("scope") or "") or None,
    }


def _discover_oauth_metadata(
    client: httpx.Client,
    endpoint: str,
) -> dict[str, Any]:
    """Discover OpenAlex OAuth 2.1 metadata via RFC 9728 and RFC 8414 well-known endpoints."""
    parsed = urllib.parse.urlsplit(endpoint)
    origin = _origin_of(endpoint)
    path_suffix = parsed.path.rstrip("/")

    resource_meta: dict[str, Any] = {}
    for candidate in (
        f"{origin}/.well-known/oauth-protected-resource{path_suffix}",
        f"{origin}/.well-known/oauth-protected-resource",
    ):
        try:
            resp = client.get(candidate)
        except httpx.HTTPError as exc:
            raise OpenAlexBridgeError(
                f"OAuth resource metadata discovery failed at {candidate}: {redact_secrets(str(exc))}"
            ) from exc
        if resp.status_code == 200:
            try:
                body = resp.json()
            except ValueError as exc:
                raise OpenAlexBridgeError(f"Invalid OAuth resource metadata JSON from {candidate}: {exc}") from exc
            if isinstance(body, dict):
                resource_meta = body
                break

    resource_uri = _validate_https_url(
        str(resource_meta.get("resource") or endpoint),
        label="OAuth resource URI",
    )
    auth_servers = resource_meta.get("authorization_servers")
    auth_server = origin
    if isinstance(auth_servers, list) and auth_servers and isinstance(auth_servers[0], str):
        auth_server = _validate_https_url(auth_servers[0], label="OAuth authorization server")

    scopes_raw = resource_meta.get("scopes_supported")
    if isinstance(scopes_raw, list) and scopes_raw:
        scope = " ".join(str(s).strip() for s in scopes_raw if str(s).strip()) or OPENALEX_OAUTH_SCOPE_DEFAULT
    else:
        scope = OPENALEX_OAUTH_SCOPE_DEFAULT

    as_url = f"{auth_server}/.well-known/oauth-authorization-server"
    try:
        as_resp = client.get(as_url)
    except httpx.HTTPError as exc:
        raise OpenAlexBridgeError(
            f"OAuth authorization server discovery failed at {as_url}: {redact_secrets(str(exc))}"
        ) from exc
    if as_resp.status_code != 200:
        raise OpenAlexBridgeError(
            f"OAuth authorization server discovery failed ({as_resp.status_code}) at {as_url}."
        )
    try:
        as_meta = as_resp.json()
    except ValueError as exc:
        raise OpenAlexBridgeError(f"Invalid OAuth authorization server metadata JSON: {exc}") from exc
    if not isinstance(as_meta, dict):
        raise OpenAlexBridgeError("Invalid OAuth authorization server metadata JSON.")

    authorization_endpoint = _validate_https_url(
        str(as_meta.get("authorization_endpoint") or ""),
        label="OAuth authorization_endpoint",
    )
    token_endpoint = _validate_https_url(
        str(as_meta.get("token_endpoint") or ""),
        label="OAuth token_endpoint",
    )
    registration_endpoint = _validate_https_url(
        str(as_meta.get("registration_endpoint") or ""),
        label="OAuth registration_endpoint",
    )
    issuer = str(as_meta.get("issuer") or auth_server).rstrip("/")
    return {
        "resource": resource_uri,
        "issuer": issuer,
        "authorization_endpoint": authorization_endpoint,
        "token_endpoint": token_endpoint,
        "registration_endpoint": registration_endpoint,
        "scope": scope,
    }


def _register_dynamic_client(
    client: httpx.Client,
    registration_endpoint: str,
    redirect_uri: str,
) -> tuple[str, Optional[str]]:
    """Register an ephemeral public PKCE OAuth client with OpenAlex."""
    payload = {
        "client_name": OPENALEX_CLIENT_NAME,
        "redirect_uris": [redirect_uri],
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "token_endpoint_auth_method": "none",
    }
    try:
        resp = client.post(registration_endpoint, json=payload)
    except httpx.HTTPError as exc:
        raise OpenAlexBridgeError(f"OAuth client registration request failed: {redact_secrets(str(exc))}") from exc
    if resp.status_code not in (200, 201):
        detail = redact_secrets(resp.text[:300])
        raise OpenAlexBridgeError(f"OAuth client registration failed (HTTP {resp.status_code}): {detail}")
    try:
        body = resp.json()
    except ValueError as exc:
        raise OpenAlexBridgeError(f"OAuth client registration returned invalid JSON: {exc}") from exc
    if not isinstance(body, dict) or not str(body.get("client_id") or "").strip():
        raise OpenAlexBridgeError("OAuth client registration returned no client_id.")
    client_id = str(body["client_id"]).strip()
    client_secret = str(body.get("client_secret") or "").strip() or None
    return client_id, client_secret


class _LoopbackCallbackServer:
    """Ephemeral 127.0.0.1 HTTP server that captures a single OAuth 2.1 callback."""

    def __init__(self, expected_state: str, expected_issuer: Optional[str] = None) -> None:
        self._expected_state = expected_state
        self._expected_issuer = expected_issuer.rstrip("/") if expected_issuer else None
        self._event = threading.Event()
        self.code: Optional[str] = None
        self.error: Optional[str] = None

        parent = self

        class _Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

            def _send_html(self, status: int, title: str, message: str) -> None:
                body = (
                    "<!doctype html><html><head><meta charset='utf-8'>"
                    f"<title>{html.escape(title)}</title></head>"
                    "<body style='font-family:system-ui,sans-serif;max-width:520px;margin:48px auto;padding:0 16px'>"
                    f"<h2>{html.escape(title)}</h2>"
                    f"<p>{html.escape(message)}</p>"
                    "</body></html>"
                ).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:  # noqa: N802
                parsed = urllib.parse.urlsplit(self.path)
                if parsed.path != "/callback":
                    self._send_html(HTTPStatus.NOT_FOUND, "Not Found", "Expected /callback.")
                    return

                params = urllib.parse.parse_qs(parsed.query, keep_blank_values=False)
                err = (params.get("error") or [""])[0].strip()
                err_desc = (params.get("error_description") or [""])[0].strip()
                state = (params.get("state") or [""])[0]
                code = (params.get("code") or [""])[0].strip()
                iss = (params.get("iss") or [""])[0].strip().rstrip("/")

                if not state or not hmac.compare_digest(state, parent._expected_state):
                    self._send_html(
                        HTTPStatus.BAD_REQUEST,
                        "Invalid OAuth state",
                        "State parameter mismatch. Return to the terminal and try again.",
                    )
                    return

                if iss and parent._expected_issuer and iss != parent._expected_issuer:
                    self._send_html(
                        HTTPStatus.BAD_REQUEST,
                        "Invalid OAuth issuer",
                        "Issuer parameter mismatch. Return to the terminal and try again.",
                    )
                    return

                if err:
                    detail = f"{err}: {err_desc}" if err_desc else err
                    parent.error = f"OpenAlex authorization refused ({detail})."
                    parent._event.set()
                    self._send_html(
                        HTTPStatus.BAD_REQUEST,
                        "OpenAlex sign-in cancelled",
                        f"Authorization failed: {detail}. You may close this tab.",
                    )
                    return

                if not code:
                    self._send_html(
                        HTTPStatus.BAD_REQUEST,
                        "Missing authorization code",
                        "No authorization code was returned. Return to the terminal and try again.",
                    )
                    return

                parent.code = code
                parent._event.set()
                self._send_html(
                    HTTPStatus.OK,
                    "OpenAlex sign-in complete",
                    "Sitaka OpenAlex MCP Bridge is now signed in. You can close this tab and restart openalex-mcp in Antigravity.",
                )

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)

    @property
    def redirect_uri(self) -> str:
        port = int(self._httpd.server_address[1])
        return f"http://127.0.0.1:{port}/callback"

    def start(self) -> None:
        self._thread.start()

    def wait(self, timeout: float) -> str:
        if not self._event.wait(timeout):
            raise OpenAlexBridgeError(
                f"Timed out after {int(timeout)}s waiting for OpenAlex OAuth browser approval."
            )
        if self.error:
            raise OpenAlexBridgeError(self.error)
        if not self.code:
            raise OpenAlexBridgeError("OAuth callback completed without an authorization code.")
        return self.code

    def close(self) -> None:
        with contextlib.suppress(Exception):
            self._httpd.shutdown()
        with contextlib.suppress(Exception):
            self._httpd.server_close()
        self._thread.join(timeout=2.0)


def login_openalex_bridge(
    *,
    endpoint: Optional[str] = None,
    token_path: Optional[Path] = None,
    open_browser: bool = True,
    timeout: int = DEFAULT_LOGIN_TIMEOUT_SECONDS,
    http_client: Optional[httpx.Client] = None,
    on_authorize_url: Optional[Any] = None,
) -> dict[str, Any]:
    """Run interactive OAuth 2.1 PKCE login for OpenAlex MCP and persist tokens."""
    resolved_endpoint = resolve_openalex_mcp_url(endpoint)
    target_path = token_path or default_token_path()
    owns_client = http_client is None
    client = http_client or httpx.Client(
        timeout=httpx.Timeout(30.0),
        headers={"User-Agent": build_user_agent()},
        follow_redirects=False,
    )

    try:
        meta = _discover_oauth_metadata(client, resolved_endpoint)
        state = secrets.token_urlsafe(32)
        code_verifier, code_challenge = _make_pkce_pair()

        callback_server = _LoopbackCallbackServer(state, expected_issuer=meta["issuer"])
        callback_server.start()
        try:
            redirect_uri = callback_server.redirect_uri
            client_id, client_secret = _register_dynamic_client(
                client,
                meta["registration_endpoint"],
                redirect_uri,
            )

            auth_params = {
                "response_type": "code",
                "client_id": client_id,
                "redirect_uri": redirect_uri,
                "scope": meta["scope"],
                "state": state,
                "code_challenge": code_challenge,
                "code_challenge_method": "S256",
                "resource": meta["resource"],
            }
            authorize_url = f"{meta['authorization_endpoint']}?{urllib.parse.urlencode(auth_params)}"

            if callable(on_authorize_url):
                on_authorize_url(authorize_url)
            if open_browser:
                with contextlib.suppress(Exception):
                    webbrowser.open(authorize_url)

            code = callback_server.wait(timeout=float(timeout))
        finally:
            callback_server.close()

        token_form: dict[str, str] = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri,
            "client_id": client_id,
            "code_verifier": code_verifier,
            "resource": meta["resource"],
        }
        if client_secret:
            token_form["client_secret"] = client_secret

        try:
            token_resp = client.post(
                meta["token_endpoint"],
                data=token_form,
                headers={"Accept": "application/json"},
            )
        except httpx.HTTPError as exc:
            raise OpenAlexBridgeError(f"OAuth token exchange request failed: {redact_secrets(str(exc))}") from exc
        if token_resp.status_code != 200:
            detail = redact_secrets(token_resp.text[:300])
            raise OpenAlexBridgeError(f"OAuth token exchange failed (HTTP {token_resp.status_code}): {detail}")

        try:
            token_body = token_resp.json()
        except ValueError as exc:
            raise OpenAlexBridgeError(f"OAuth token endpoint returned invalid JSON: {exc}") from exc
        if not isinstance(token_body, dict) or not str(token_body.get("access_token") or "").strip():
            raise OpenAlexBridgeError("OAuth token endpoint returned no access_token.")

        now = time.time()
        expires_in = token_body.get("expires_in")
        expires_at = now + float(expires_in) if isinstance(expires_in, (int, float)) and expires_in > 0 else now + 3600.0

        saved: dict[str, Any] = {
            "endpoint": resolved_endpoint,
            "resource": meta["resource"],
            "issuer": meta["issuer"],
            "token_endpoint": meta["token_endpoint"],
            "client_id": client_id,
            "access_token": str(token_body["access_token"]).strip(),
            "refresh_token": str(token_body.get("refresh_token") or "").strip() or None,
            "token_type": str(token_body.get("token_type") or "Bearer"),
            "scope": str(token_body.get("scope") or meta["scope"]),
            "expires_at": expires_at,
            "obtained_at": now,
        }
        if client_secret:
            saved["client_secret"] = client_secret

        try:
            save_tokens(saved, target_path)
        except OSError as exc:
            raise OpenAlexBridgeError(f"Failed to save OpenAlex OAuth tokens: {exc}") from exc
        return get_openalex_bridge_status(target_path, endpoint=resolved_endpoint)
    finally:
        if owns_client:
            client.close()


def _parse_mcp_http_response(resp: httpx.Response) -> list[dict[str, Any]]:
    """Decode zero, one, or multiple JSON-RPC messages from a POST /mcp response."""
    if resp.status_code in (202, 204):
        return []
    body = resp.text.strip()
    if not body:
        return []

    content_type = (resp.headers.get("content-type") or "").lower()
    if "text/event-stream" in content_type or body.startswith("event:") or body.startswith("data:"):
        messages: list[dict[str, Any]] = []
        event_data_lines: list[str] = []

        def _flush_event() -> None:
            if not event_data_lines:
                return
            joined = "\n".join(event_data_lines).strip()
            event_data_lines.clear()
            if not joined or joined == "[DONE]":
                return
            try:
                parsed = json.loads(joined)
            except json.JSONDecodeError:
                return
            if isinstance(parsed, dict):
                messages.append(parsed)
            elif isinstance(parsed, list):
                messages.extend(item for item in parsed if isinstance(item, dict))

        for line in body.splitlines():
            if not line.strip():
                _flush_event()
            elif line.startswith("data:"):
                event_data_lines.append(line[5:].lstrip())
        _flush_event()
        if not messages:
            raise OpenAlexBridgeError("Could not parse JSON-RPC payload from OpenAlex SSE POST response.")
        return messages

    try:
        parsed = resp.json()
    except json.JSONDecodeError as exc:
        raise OpenAlexBridgeError(f"Invalid JSON from OpenAlex MCP server: {exc}") from exc

    if isinstance(parsed, dict):
        return [parsed]
    if isinstance(parsed, list):
        return [item for item in parsed if isinstance(item, dict)]
    raise OpenAlexBridgeError("Unexpected non-object JSON-RPC payload from OpenAlex MCP server.")


class OpenAlexBridge:
    """Async POST-only JSON-RPC 2.0 stdio proxy for https://mcp.openalex.org/mcp."""

    def __init__(
        self,
        *,
        endpoint: Optional[str] = None,
        token_path: Optional[Path] = None,
        http_client: Optional[httpx.AsyncClient] = None,
        request_timeout: float = DEFAULT_REQUEST_TIMEOUT_SECONDS,
    ) -> None:
        self.endpoint = resolve_openalex_mcp_url(endpoint)
        self.token_path = token_path or default_token_path()
        self._external_client = http_client
        self._request_timeout = request_timeout
        self._token_lock = asyncio.Lock()
        self._cached_tokens: Optional[dict[str, Any]] = None
        self._cached_mtime_ns: Optional[int] = None
        self._protocol_version: str = DEFAULT_PROTOCOL_VERSION
        self._session_id: Optional[str] = None
        self._in_flight: dict[Any, asyncio.Task[None]] = {}
        self._cancelled_tasks: set[asyncio.Task[None]] = set()

    def _reload_tokens_if_changed(self) -> Optional[dict[str, Any]]:
        try:
            mtime_ns = self.token_path.stat().st_mtime_ns
        except OSError:
            self._cached_tokens = None
            self._cached_mtime_ns = None
            return None
        if self._cached_tokens is None or self._cached_mtime_ns != mtime_ns:
            self._cached_tokens = load_tokens(self.token_path)
            self._cached_mtime_ns = mtime_ns
        return self._cached_tokens

    async def _ensure_valid_access_token(
        self,
        client: httpx.AsyncClient,
        *,
        force_refresh: bool = False,
        rejected_token: Optional[str] = None,
    ) -> str:
        async with self._token_lock:
            tokens = self._reload_tokens_if_changed()
            if not tokens:
                raise OpenAlexAuthRequiredError(
                    "OpenAlex bridge is not signed in. Run 'sitaka-research openalex-bridge login' "
                    "(or '<sitaka-python> -m sitaka_research.cli openalex-bridge login'), then retry."
                )

            access_token = str(tokens.get("access_token") or "").strip()
            refresh_token = str(tokens.get("refresh_token") or "").strip()
            raw_exp = tokens.get("expires_at")
            expires_at = float(raw_exp) if isinstance(raw_exp, (int, float)) else 0.0
            skew = TOKEN_REFRESH_SKEW_SECONDS if refresh_token else 0.0
            is_expired = expires_at > 0 and time.time() >= expires_at - skew

            if force_refresh and rejected_token and access_token and access_token != rejected_token and not is_expired:
                return access_token

            needs_refresh = force_refresh or not access_token or is_expired
            if not needs_refresh:
                return access_token

            if not refresh_token:
                raise OpenAlexAuthRequiredError(
                    "OpenAlex access token expired and no refresh token is saved. "
                    "Run 'sitaka-research openalex-bridge login' to sign in again."
                )

            token_endpoint_raw = str(tokens.get("token_endpoint") or "").strip()
            client_id = str(tokens.get("client_id") or "").strip()
            if not token_endpoint_raw or not client_id:
                raise OpenAlexAuthRequiredError(
                    "Saved OpenAlex OAuth metadata is incomplete. "
                    "Run 'sitaka-research openalex-bridge login' to sign in again."
                )
            token_endpoint = _validate_https_url(token_endpoint_raw, label="OAuth token_endpoint")
            resource_uri = str(tokens.get("resource") or self.endpoint)
            loaded_gen = _token_generation(tokens)

            form: dict[str, str] = {
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": client_id,
                "resource": resource_uri,
            }
            client_secret = str(tokens.get("client_secret") or "").strip()
            if client_secret:
                form["client_secret"] = client_secret

            try:
                resp = await client.post(
                    token_endpoint,
                    data=form,
                    headers={"Accept": "application/json"},
                )
            except httpx.HTTPError as exc:
                raise OpenAlexBridgeError(f"Failed to refresh OpenAlex OAuth token: {redact_secrets(str(exc))}") from exc

            if resp.status_code != 200:
                raise OpenAlexAuthRequiredError(
                    f"OpenAlex OAuth token refresh failed (HTTP {resp.status_code}). "
                    "Run 'sitaka-research openalex-bridge login' to sign in again."
                )

            try:
                body = resp.json()
            except ValueError as exc:
                raise OpenAlexBridgeError(f"OpenAlex OAuth refresh returned invalid JSON: {exc}") from exc
            if not isinstance(body, dict) or not str(body.get("access_token") or "").strip():
                raise OpenAlexAuthRequiredError(
                    "OpenAlex OAuth refresh returned no access_token. "
                    "Run 'sitaka-research openalex-bridge login' to sign in again."
                )

            now = time.time()
            expires_in = body.get("expires_in")
            new_expires_at = (
                now + float(expires_in) if isinstance(expires_in, (int, float)) and expires_in > 0 else now + 3600.0
            )
            updated = dict(tokens)
            updated["access_token"] = str(body["access_token"]).strip()
            if str(body.get("refresh_token") or "").strip():
                updated["refresh_token"] = str(body["refresh_token"]).strip()
            updated["expires_at"] = new_expires_at
            updated["obtained_at"] = now

            try:
                with _token_file_lock(self.token_path):
                    disk_tokens = load_tokens(self.token_path)
                    if disk_tokens is None:
                        self._cached_tokens = None
                        self._cached_mtime_ns = None
                        raise OpenAlexAuthRequiredError(
                            "OpenAlex OAuth tokens were cleared during refresh. "
                            "Run 'sitaka-research openalex-bridge login' to sign in again."
                        )
                    if _token_generation(disk_tokens) != loaded_gen:
                        self._cached_tokens = None
                        self._cached_mtime_ns = None
                        disk_access = str(disk_tokens.get("access_token") or "").strip()
                        if disk_access and (not force_refresh or disk_access != rejected_token):
                            return disk_access
                        raise OpenAlexAuthRequiredError(
                            "OpenAlex OAuth tokens changed during refresh. "
                            "Run 'sitaka-research openalex-bridge login' to sign in again."
                        )
                    updated["token_generation"] = loaded_gen + 1
                    _write_tokens_atomic(updated, self.token_path)
            except OSError as exc:
                raise OpenAlexBridgeError(f"Failed to save refreshed OpenAlex OAuth tokens: {exc}") from exc

            # Reload on the next call; another process may replace the file after saving.
            self._cached_tokens = None
            self._cached_mtime_ns = None
            return str(updated["access_token"])

    def _build_post_headers(self, access_token: str, *, include_protocol_version: bool) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "User-Agent": build_user_agent(),
        }
        if include_protocol_version and self._protocol_version:
            headers["Mcp-Protocol-Version"] = self._protocol_version
        if self._session_id:
            headers["Mcp-Session-Id"] = self._session_id
        return headers

    async def forward_message(
        self,
        msg: dict[str, Any],
        client: httpx.AsyncClient,
    ) -> list[dict[str, Any]]:
        """Forward one JSON-RPC 2.0 message to OpenAlex via HTTP POST only."""
        method = msg.get("method")
        req_id = msg.get("id")
        is_notification = req_id is None

        if method == "notifications/cancelled":
            params = msg.get("params") if isinstance(msg.get("params"), dict) else {}
            target_id = params.get("requestId")
            if target_id is not None:
                task = self._in_flight.get(target_id)
                if task is not None and not task.done():
                    self._cancelled_tasks.add(task)
                    task.cancel()
            return []

        if method == "initialize":
            params = msg.get("params")
            if isinstance(params, dict) and isinstance(params.get("protocolVersion"), str):
                ver = params["protocolVersion"].strip()
                if ver:
                    self._protocol_version = ver

        include_version = method != "initialize"

        try:
            access_token = await self._ensure_valid_access_token(client, force_refresh=False)
            resp = await client.post(
                self.endpoint,
                json=msg,
                headers=self._build_post_headers(access_token, include_protocol_version=include_version),
            )
            if resp.status_code == 401:
                access_token = await self._ensure_valid_access_token(
                    client,
                    force_refresh=True,
                    rejected_token=access_token,
                )
                resp = await client.post(
                    self.endpoint,
                    json=msg,
                    headers=self._build_post_headers(access_token, include_protocol_version=include_version),
                )
        except OpenAlexAuthRequiredError as exc:
            if is_notification:
                print(f"[openalex-bridge] {exc}", file=sys.stderr, flush=True)
                return []
            return [
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": JSONRPC_AUTH_REQUIRED_CODE, "message": str(exc)},
                }
            ]
        except (httpx.HTTPError, OpenAlexBridgeError) as exc:
            safe_msg = redact_secrets(str(exc))
            if is_notification:
                print(f"[openalex-bridge] POST error: {safe_msg}", file=sys.stderr, flush=True)
                return []
            return [
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": JSONRPC_UPSTREAM_ERROR_CODE, "message": f"OpenAlex MCP POST failed: {safe_msg}"},
                }
            ]

        session_hdr = (resp.headers.get("mcp-session-id") or "").strip()
        if session_hdr:
            self._session_id = session_hdr

        if resp.status_code == 401:
            auth_msg = (
                "OpenAlex MCP rejected the OAuth token (HTTP 401). "
                "Run 'sitaka-research openalex-bridge login' to sign in again."
            )
            if is_notification:
                print(f"[openalex-bridge] {auth_msg}", file=sys.stderr, flush=True)
                return []
            return [
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": JSONRPC_AUTH_REQUIRED_CODE, "message": auth_msg},
                }
            ]

        if resp.status_code >= 400:
            detail = redact_secrets(resp.text[:300]).strip()
            err_msg = f"OpenAlex MCP HTTP {resp.status_code}: {detail}" if detail else f"OpenAlex MCP HTTP {resp.status_code}"
            if is_notification:
                print(f"[openalex-bridge] {err_msg}", file=sys.stderr, flush=True)
                return []
            return [
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": JSONRPC_UPSTREAM_ERROR_CODE, "message": err_msg},
                }
            ]

        try:
            outgoing = _parse_mcp_http_response(resp)
        except OpenAlexBridgeError as exc:
            if is_notification:
                print(f"[openalex-bridge] {exc}", file=sys.stderr, flush=True)
                return []
            return [
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": JSONRPC_UPSTREAM_ERROR_CODE, "message": str(exc)},
                }
            ]

        if method == "initialize":
            for item in outgoing:
                res = item.get("result")
                if isinstance(res, dict) and isinstance(res.get("protocolVersion"), str):
                    ver = res["protocolVersion"].strip()
                    if ver:
                        self._protocol_version = ver

        return outgoing

    async def serve_stdio_async(
        self,
        in_stream: TextIO,
        out_stream: TextIO,
        *,
        isolate_stdout: bool = True,
    ) -> int:
        """Serve newline-delimited JSON-RPC 2.0 MCP traffic over stdio until EOF."""
        write_lock = asyncio.Lock()
        semaphore = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)
        active_tasks: set[asyncio.Task[None]] = set()

        async def _write_json(payload: dict[str, Any]) -> None:
            async with write_lock:
                out_stream.write(json.dumps(payload, ensure_ascii=False) + "\n")
                out_stream.flush()

        owns_client = self._external_client is None
        client = self._external_client or httpx.AsyncClient(
            timeout=httpx.Timeout(self._request_timeout, connect=15.0),
            follow_redirects=False,
        )

        async def _dispatch_request(parsed: dict[str, Any], req_id: Any) -> None:
            current_task = asyncio.current_task()
            try:
                async with semaphore:
                    responses = await self.forward_message(parsed, client)
                if current_task not in self._cancelled_tasks:
                    for item in responses:
                        await _write_json(item)
            except asyncio.CancelledError:
                return
            finally:
                if current_task is not None:
                    if self._in_flight.get(req_id) is current_task:
                        self._in_flight.pop(req_id, None)
                    self._cancelled_tasks.discard(current_task)
                else:
                    self._in_flight.pop(req_id, None)

        cm: Any = contextlib.redirect_stdout(sys.stderr) if isolate_stdout else contextlib.nullcontext()
        with cm:
            try:
                while True:
                    raw_line = await asyncio.to_thread(in_stream.readline)
                    if not raw_line:
                        break
                    line = raw_line.strip()
                    if not line:
                        continue
                    try:
                        parsed = json.loads(line)
                    except json.JSONDecodeError as exc:
                        await _write_json(
                            {
                                "jsonrpc": "2.0",
                                "id": None,
                                "error": {"code": -32700, "message": f"Parse error: {exc}"},
                            }
                        )
                        continue

                    if not isinstance(parsed, dict):
                        await _write_json(
                            {
                                "jsonrpc": "2.0",
                                "id": None,
                                "error": {"code": -32600, "message": "Invalid Request: expected a JSON object."},
                            }
                        )
                        continue

                    req_id = parsed.get("id")
                    if req_id is not None and (not isinstance(req_id, (str, int, float)) or isinstance(req_id, bool)):
                        await _write_json(
                            {
                                "jsonrpc": "2.0",
                                "id": None,
                                "error": {
                                    "code": -32600,
                                    "message": "Invalid Request: 'id' must be a string, number, or null.",
                                },
                            }
                        )
                        continue

                    method = parsed.get("method")
                    if req_id is None or method in ("initialize", "ping"):
                        responses = await self.forward_message(parsed, client)
                        for item in responses:
                            await _write_json(item)
                        continue

                    if req_id in self._in_flight and not self._in_flight[req_id].done():
                        await _write_json(
                            {
                                "jsonrpc": "2.0",
                                "id": req_id,
                                "error": {
                                    "code": -32600,
                                    "message": f"Invalid Request: duplicate in-flight request id {req_id!r}.",
                                },
                            }
                        )
                        continue

                    task = asyncio.create_task(_dispatch_request(parsed, req_id))
                    self._in_flight[req_id] = task
                    active_tasks.add(task)
                    task.add_done_callback(active_tasks.discard)
            finally:
                if active_tasks:
                    await asyncio.gather(*list(active_tasks), return_exceptions=True)
                if owns_client:
                    await client.aclose()
        return 0


def run_openalex_bridge_stdio(
    *,
    endpoint: Optional[str] = None,
    token_path: Optional[Path] = None,
) -> int:
    """Configure UTF-8 stdio streams and run the POST-only OpenAlex MCP bridge."""
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            with contextlib.suppress(Exception):
                reconf(encoding="utf-8")
    bridge = OpenAlexBridge(endpoint=endpoint, token_path=token_path)
    return asyncio.run(bridge.serve_stdio_async(sys.stdin, sys.stdout))
