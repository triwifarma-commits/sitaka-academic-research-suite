"""Zero-dependency standalone desktop window server for the Sitaka Setup Wizard.

Serves the bundled single-file Setup Wizard UI (``src/sitaka_research/ui/setup_wizard.html``)
over a loopback-only stdlib HTTP server (``127.0.0.1:0``) and opens it in Chromium/Edge
App Mode (``--app=...``) with automatic fallback to the system default browser.
"""

from __future__ import annotations

import asyncio
import html
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.parse
import webbrowser
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Optional

from .config import load_env, redact_secrets
from .providers.registry import collect_doctor_status
from .resolver import verify_doi
from .setup_core import (
    _parse_mcp_selection,
    _parse_platforms,
    create_desktop_shortcut,
    default_env_path,
    get_wizard_state,
    preview_or_apply_stage4_mcp,
    preview_or_apply_uninstall_mcp,
    run_mendeley_login_action,
    save_env_updates,
    save_shared_email,
    test_wizard_key,
)

STANDALONE_CONFIG_MARKER = "<!-- __SITAKA_STANDALONE_CONFIG__ -->"
DEFAULT_SHUTDOWN_GRACE_SECONDS = 5.0
DEFAULT_SSE_KEEPALIVE_SECONDS = 1.0
MAX_REQUEST_BODY_BYTES = 1_048_576  # 1 MiB

ALLOWED_WIZARD_TOOLS: frozenset[str] = frozenset(
    {
        "setup_wizard_get_state",
        "setup_wizard_save_email",
        "setup_wizard_test_key",
        "setup_wizard_save_env",
        "setup_wizard_preview_mcp",
        "setup_wizard_apply_mcp",
        "setup_wizard_uninstall_mcp",
        "setup_wizard_mendeley_login",
        "setup_wizard_create_shortcut",
        "doctor",
        "verify_doi",
    }
)

STAGE_TO_TAB: dict[int, str] = {
    1: "stage1",
    2: "stage2",
    3: "stage3",
    4: "stage4",
    5: "stage5",
}

_SECURITY_CSP = (
    "default-src 'none'; "
    "script-src 'unsafe-inline'; "
    "style-src 'unsafe-inline'; "
    "connect-src 'self'; "
    "img-src 'self' data:; "
    "frame-ancestors 'none'"
)


def _read_setup_wizard_html() -> str:
    """Load the bundled Setup Wizard HTML (honoring SITAKA_SETUP_APP_HTML override)."""
    override = os.getenv("SITAKA_SETUP_APP_HTML", "").strip()
    if override:
        override_path = Path(override)
        if override_path.is_file():
            return override_path.read_text(encoding="utf-8")
    packaged = Path(__file__).resolve().parent / "ui" / "setup_wizard.html"
    if packaged.is_file():
        return packaged.read_text(encoding="utf-8")
    raise FileNotFoundError(f"Bundled Setup Wizard UI not found at {packaged}")


def _escape_json_for_inline_script(payload: dict[str, Any]) -> str:
    """Serialize JSON safely for embedding inside an inline HTML <script> tag."""
    raw = json.dumps(payload, ensure_ascii=False)
    return (
        raw.replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def render_standalone_html(raw_html: str, config: dict[str, Any]) -> str:
    """Inject runtime standalone configuration into the Setup Wizard HTML."""
    config_json = _escape_json_for_inline_script(config)
    snippet = f"<script>window.__SITAKA_STANDALONE__={config_json};</script>"
    if STANDALONE_CONFIG_MARKER in raw_html:
        return raw_html.replace(STANDALONE_CONFIG_MARKER, snippet, 1)
    idx = raw_html.lower().rfind("<script")
    if idx != -1:
        return raw_html[:idx] + snippet + "\n  " + raw_html[idx:]
    return raw_html + "\n" + snippet


def _validate_open_url(raw_url: str) -> Optional[str]:
    """Allow only clean http:// or https:// URLs with a non-empty host."""
    cleaned = raw_url.strip()
    if not cleaned or any(ch in cleaned for ch in ("\r", "\n", "\x00")):
        return None
    parsed = urllib.parse.urlparse(cleaned)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        return None
    return cleaned


def _find_windows_app_path(exe_name: str) -> Optional[str]:
    """Resolve a registered Windows executable path via the standard App Paths registry key."""
    try:
        import winreg
    except ImportError:
        return None

    subkey = rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe_name}"
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, subkey) as key:
                raw_val, _ = winreg.QueryValueEx(key, "")
        except OSError:
            continue
        if isinstance(raw_val, str):
            candidate = os.path.expandvars(raw_val.strip().strip('"'))
            if candidate and Path(candidate).is_file():
                return candidate
    return None


def find_app_mode_browser() -> Optional[str]:
    """Locate a Chromium-based browser that supports ``--app=`` standalone windows."""
    if os.name == "nt":
        for exe_name in ("msedge.exe", "msedge", "chrome.exe", "chrome", "brave.exe", "brave", "chromium.exe"):
            found = shutil.which(exe_name)
            if found:
                return found

        for exe_name in ("msedge.exe", "chrome.exe", "brave.exe", "chromium.exe"):
            found = _find_windows_app_path(exe_name)
            if found:
                return found
        return None

    if sys.platform == "darwin":
        mac_rel_candidates = (
            Path("Google Chrome.app") / "Contents" / "MacOS" / "Google Chrome",
            Path("Microsoft Edge.app") / "Contents" / "MacOS" / "Microsoft Edge",
            Path("Brave Browser.app") / "Contents" / "MacOS" / "Brave Browser",
            Path("Chromium.app") / "Contents" / "MacOS" / "Chromium",
        )
        for app_root in (Path("/Applications"), Path.home() / "Applications"):
            for rel in mac_rel_candidates:
                candidate = app_root / rel
                if candidate.is_file():
                    return str(candidate)
        return None

    for cmd_name in (
        "google-chrome",
        "google-chrome-stable",
        "microsoft-edge",
        "microsoft-edge-stable",
        "chromium",
        "chromium-browser",
        "brave-browser",
    ):
        found = shutil.which(cmd_name)
        if found:
            return found
    return None


def launch_wizard_window(url: str) -> str:
    """Open the wizard URL in Chromium/Edge App Mode, falling back to the default browser."""
    browser_exe = find_app_mode_browser()
    if browser_exe:
        cmd = [
            browser_exe,
            f"--app={url}",
            "--new-window",
            "--window-size=1040,820",
        ]
        try:
            subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                close_fds=True,
            )
            return "app_mode"
        except OSError:
            pass

    try:
        if webbrowser.open(url):
            return "browser"
    except Exception:  # noqa: BLE001
        pass
    return "manual"


def _dispatch_wizard_tool(
    server: StandaloneWizardServer,
    name: str,
    arguments: dict[str, Any],
) -> tuple[int, dict[str, Any]]:
    """Execute one allowlisted Setup Wizard tool action against server.env_path."""
    if name not in ALLOWED_WIZARD_TOOLS:
        return HTTPStatus.BAD_REQUEST, {"ok": False, "error": f"Unsupported wizard tool: {name}"}

    if name == "setup_wizard_get_state":
        return HTTPStatus.OK, get_wizard_state(env_path=server.env_path)

    if name == "setup_wizard_save_email":
        email = str(arguments.get("email") or "").strip()
        if not email:
            return HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Parameter 'email' must be a non-empty string."}
        with server.write_lock:
            res = save_shared_email(email, env_path=server.env_path)
        return HTTPStatus.OK, res

    if name == "setup_wizard_test_key":
        var = str(arguments.get("var") or "").strip()
        value = str(arguments.get("value") or "").strip()
        use_saved = bool(arguments.get("use_saved"))
        secondary = str(arguments.get("secondary_value") or "").strip()
        res = test_wizard_key(
            var,
            value,
            secondary_value=secondary,
            use_saved=use_saved,
            env_path=server.env_path,
        )
        if not res.get("ok"):
            return HTTPStatus.BAD_REQUEST, {"ok": False, "error": res.get("error", "Live key test failed.")}
        return HTTPStatus.OK, {"status": res["status"], "message": res["message"]}

    if name == "setup_wizard_save_env":
        raw_updates = arguments.get("updates")
        if not isinstance(raw_updates, dict) or not raw_updates:
            return HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Parameter 'updates' must be a non-empty object."}
        cleaned_updates = {str(k): str(v) for k, v in raw_updates.items()}
        with server.write_lock:
            res = save_env_updates(cleaned_updates, env_path=server.env_path)
        return HTTPStatus.OK, res

    if name == "setup_wizard_uninstall_mcp":
        targets = (arguments.get("mcps"), arguments.get("hosts"))
        if not all(isinstance(t, list) and all(isinstance(x, str) for x in t) for t in targets):
            return HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Parameters 'mcps' and 'hosts' must be arrays of strings."}
        with server.write_lock:
            return HTTPStatus.OK, preview_or_apply_uninstall_mcp(
                *targets,
                dry_run=arguments.get("dry_run") is not False,
                remove_venv=arguments.get("remove_venv") is True,
            )

    if name == "setup_wizard_mendeley_login":
        return HTTPStatus.OK, run_mendeley_login_action(
            arguments.get("action"), arguments.get("client_id", ""), arguments.get("client_secret", "")
        )

    if name in ("setup_wizard_preview_mcp", "setup_wizard_apply_mcp"):
        raw_mcps = arguments.get("mcps")
        raw_hosts = arguments.get("hosts")
        if not isinstance(raw_mcps, list) or not all(isinstance(m, str) for m in raw_mcps):
            return HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Parameter 'mcps' must be an array of strings."}
        if not isinstance(raw_hosts, list) or not all(isinstance(h, str) for h in raw_hosts):
            return HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Parameter 'hosts' must be an array of strings."}
        install_skills = bool(arguments.get("install_skills", False))
        include_shared_skills = bool(arguments.get("include_shared_skills", False))
        is_dry_run = name == "setup_wizard_preview_mcp"
        if is_dry_run:
            res = preview_or_apply_stage4_mcp(
                raw_mcps,
                raw_hosts,
                dry_run=True,
                env_path=server.env_path,
                install_skills=install_skills,
                include_shared_skills=include_shared_skills,
            )
        else:
            with server.write_lock:
                res = preview_or_apply_stage4_mcp(
                    raw_mcps,
                    raw_hosts,
                    dry_run=False,
                    env_path=server.env_path,
                    install_skills=install_skills,
                    include_shared_skills=include_shared_skills,
                )
        if not res.get("ok") and not res.get("error"):
            failed_hosts = [
                f"{r.get('host')}: {r.get('message')}"
                for r in [*(res.get("results") or []), *(res.get("skills_results") or [])]
                if isinstance(r, dict) and r.get("status") == "error"
            ]
            res = dict(res)
            res["error"] = "; ".join(failed_hosts) if failed_hosts else "Stage 4 setup operation failed."
        return HTTPStatus.OK, res

    if name == "setup_wizard_create_shortcut":
        with server.write_lock:
            res = create_desktop_shortcut()
        return HTTPStatus.OK, res

    if name == "doctor":
        if server.env_path.is_file():
            load_env(server.env_path, override=True)
        return HTTPStatus.OK, collect_doctor_status()

    if name == "verify_doi":
        doi = str(arguments.get("doi") or "").strip()
        if not doi:
            return HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Parameter 'doi' must be a non-empty string."}
        include_citations = bool(arguments.get("include_citations", False))
        if server.env_path.is_file():
            load_env(server.env_path, override=True)
        card = asyncio.run(verify_doi(doi, include_citations=include_citations))
        return HTTPStatus.OK, card

    return HTTPStatus.BAD_REQUEST, {"ok": False, "error": f"Unknown tool: {name}"}


class StandaloneWizardServer(ThreadingHTTPServer):
    """Loopback-only threaded HTTP server hosting the standalone Sitaka Setup Wizard."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        *,
        env_path: Optional[Path] = None,
        initial_stage: Optional[str] = None,
        initial_platforms: Optional[list[str]] = None,
        initial_mcps: Optional[list[str]] = None,
        auto_shutdown: bool = True,
        shutdown_grace_seconds: float = DEFAULT_SHUTDOWN_GRACE_SECONDS,
        sse_keepalive_seconds: float = DEFAULT_SSE_KEEPALIVE_SECONDS,
        raw_html: Optional[str] = None,
    ) -> None:
        self.env_path: Path = env_path or default_env_path()
        self.token: str = secrets.token_urlsafe(32)
        self.bootstrap_code: str = secrets.token_urlsafe(32)
        self.session_cookie: str = secrets.token_urlsafe(32)
        self._bootstrap_consumed: bool = False
        self._launcher_dir: Optional[Path] = None
        self.initial_stage: Optional[str] = initial_stage
        self.initial_platforms: list[str] = list(initial_platforms or [])
        self.initial_mcps: list[str] = list(initial_mcps or [])
        self.auto_shutdown: bool = auto_shutdown
        self.shutdown_grace_seconds: float = max(0.05, float(shutdown_grace_seconds))
        self.sse_keepalive_seconds: float = max(0.05, float(sse_keepalive_seconds))
        self.raw_html: str = raw_html if raw_html is not None else _read_setup_wizard_html()

        self.write_lock = threading.Lock()
        self.lifecycle_lock = threading.Lock()
        self.stop_event = threading.Event()
        self.active_clients: int = 0
        self.ever_connected: bool = False
        self._shutdown_timer: Optional[threading.Timer] = None
        self._shutting_down: bool = False

        super().__init__(("127.0.0.1", 0), _WizardRequestHandler)

    @property
    def port(self) -> int:
        return int(self.server_address[1])

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/"

    @property
    def launch_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/launch?code={self.bootstrap_code}"

    def consume_bootstrap_code(self, candidate: str) -> bool:
        """Consume the single-use launch nonce in constant time."""
        cleaned = (candidate or "").strip()
        if not cleaned:
            return False
        with self.lifecycle_lock:
            if self._bootstrap_consumed:
                return False
            if secrets.compare_digest(cleaned, self.bootstrap_code):
                self._bootstrap_consumed = True
                return True
            return False

    def create_posix_launcher_url(self) -> str:
        """Write a 0600 HTML redirect file in a 0700 temp directory so the nonce stays off CLI argv."""
        launcher_dir = Path(tempfile.mkdtemp(prefix="sitaka-wizard-"))
        if os.name != "nt":
            try:
                os.chmod(launcher_dir, 0o700)
            except OSError:
                pass
        launcher_path = launcher_dir / "launch.html"
        escaped_url = html.escape(self.launch_url, quote=True)
        js_url = json.dumps(self.launch_url)
        content = (
            "<!DOCTYPE html>\n"
            '<html lang="en"><head><meta charset="utf-8">'
            f'<meta http-equiv="refresh" content="0;url={escaped_url}">'
            "<title>Opening Sitaka Setup Wizard...</title>"
            f"<script>window.location.replace({js_url});</script>"
            f'</head><body><p>Opening <a href="{escaped_url}">Sitaka Setup Wizard</a>...</p></body></html>\n'
        )
        fd = os.open(launcher_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)
        if os.name != "nt":
            try:
                os.chmod(launcher_path, 0o600)
            except OSError:
                pass
        with self.lifecycle_lock:
            prev = self._launcher_dir
            self._launcher_dir = launcher_dir
        if prev is not None and prev.exists():
            shutil.rmtree(prev, ignore_errors=True)
        return launcher_path.as_uri()

    def standalone_config(self) -> dict[str, Any]:
        cfg: dict[str, Any] = {
            "token": self.token,
            "autoShutdown": self.auto_shutdown,
        }
        if self.initial_stage:
            cfg["initialStage"] = self.initial_stage
        if self.initial_platforms:
            cfg["initialPlatforms"] = list(self.initial_platforms)
        if self.initial_mcps:
            cfg["initialMcps"] = list(self.initial_mcps)
        return cfg

    def rendered_html(self) -> str:
        return render_standalone_html(self.raw_html, self.standalone_config())

    def _cancel_timer_locked(self) -> None:
        if self._shutdown_timer is not None:
            self._shutdown_timer.cancel()
            self._shutdown_timer = None

    def _arm_grace_timer_locked(self) -> None:
        if not self.auto_shutdown or self._shutting_down:
            return
        self._cancel_timer_locked()
        timer = threading.Timer(self.shutdown_grace_seconds, self.request_shutdown)
        timer.daemon = True
        self._shutdown_timer = timer
        timer.start()

    def client_connected(self) -> None:
        with self.lifecycle_lock:
            self.active_clients += 1
            self.ever_connected = True
            self._cancel_timer_locked()

    def client_disconnected(self) -> None:
        with self.lifecycle_lock:
            self.active_clients = max(0, self.active_clients - 1)
            if self.active_clients == 0 and self.ever_connected:
                self._arm_grace_timer_locked()

    def note_closing(self) -> None:
        with self.lifecycle_lock:
            self.ever_connected = True
            if self.active_clients == 0:
                self._arm_grace_timer_locked()

    def request_shutdown(self) -> None:
        with self.lifecycle_lock:
            if self._shutting_down:
                return
            self._shutting_down = True
            self._cancel_timer_locked()
        self.stop_event.set()
        threading.Thread(target=self.shutdown, daemon=True).start()

    def server_close(self) -> None:
        with self.lifecycle_lock:
            self._shutting_down = True
            self._cancel_timer_locked()
            launcher_dir = self._launcher_dir
            self._launcher_dir = None
        self.stop_event.set()
        if launcher_dir is not None and launcher_dir.exists():
            shutil.rmtree(launcher_dir, ignore_errors=True)
        super().server_close()


class _WizardRequestHandler(BaseHTTPRequestHandler):
    """HTTP request handler with loopback Host/Origin/token guards and SSE lifecycle."""

    server: StandaloneWizardServer  # type: ignore[assignment]

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return

    def _allowed_hosts(self) -> set[str]:
        port = self.server.port
        return {f"127.0.0.1:{port}", f"localhost:{port}"}

    def _allowed_origins(self) -> set[str]:
        port = self.server.port
        return {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}

    def _check_host_and_fetch_site(self, *, check_origin: bool) -> Optional[str]:
        host = (self.headers.get("Host") or "").strip().lower()
        if host not in self._allowed_hosts():
            return "Forbidden Host header."

        fetch_site = (self.headers.get("Sec-Fetch-Site") or "").strip().lower()
        if fetch_site and fetch_site not in ("same-origin", "none"):
            return "Cross-site requests are forbidden."

        if check_origin:
            origin = (self.headers.get("Origin") or "").strip().lower()
            if origin and origin not in self._allowed_origins():
                return "Forbidden Origin header."
        return None

    def _has_valid_header_token(self) -> bool:
        candidate = (self.headers.get("X-Sitaka-Token") or "").strip()
        return bool(candidate) and secrets.compare_digest(candidate, self.server.token)

    def _has_valid_session_cookie(self) -> bool:
        raw_cookie = self.headers.get("Cookie") or ""
        if not raw_cookie:
            return False
        cookie: SimpleCookie[str] = SimpleCookie()
        try:
            cookie.load(raw_cookie)
        except Exception:  # noqa: BLE001
            cookie = SimpleCookie()
        morsel = cookie.get("sitaka_sid")
        if morsel is not None and morsel.value:
            return secrets.compare_digest(morsel.value, self.server.session_cookie)
        # Fallback when unrelated localhost cookies contain non-RFC token chars (e.g. '[' or ']').
        for part in raw_cookie.split(";"):
            name, sep, val = part.partition("=")
            if sep and name.strip() == "sitaka_sid":
                cleaned = val.strip().strip('"')
                return bool(cleaned) and secrets.compare_digest(cleaned, self.server.session_cookie)
        return False

    def _send_security_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", _SECURITY_CSP)

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(int(status))
        self._send_security_headers()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def _drain_request_body(self, limit: int = 65536) -> None:
        """Drain small unread POST bodies before sending an early 403 to prevent TCP RST on Windows."""
        raw_len = (self.headers.get("Content-Length") or "0").strip()
        try:
            length = int(raw_len)
        except ValueError:
            return
        if 0 < length <= limit:
            try:
                self.rfile.read(length)
            except OSError:
                pass

    def _read_json_body(self) -> tuple[Optional[dict[str, Any]], Optional[tuple[int, str]]]:
        raw_len = (self.headers.get("Content-Length") or "0").strip()
        try:
            length = int(raw_len)
        except ValueError:
            return None, (HTTPStatus.BAD_REQUEST, "Invalid Content-Length header.")
        if length < 0:
            return None, (HTTPStatus.BAD_REQUEST, "Invalid Content-Length header.")
        if length > MAX_REQUEST_BODY_BYTES:
            return None, (HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "Request body exceeds maximum allowed size.")
        if length == 0:
            return {}, None
        raw_bytes = self.rfile.read(length)
        try:
            parsed = json.loads(raw_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None, (HTTPStatus.BAD_REQUEST, "Request body must be valid JSON.")
        if not isinstance(parsed, dict):
            return None, (HTTPStatus.BAD_REQUEST, "Request body must be a JSON object.")
        return parsed, None

    def do_GET(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path

        if path == "/launch":
            host = (self.headers.get("Host") or "").strip().lower()
            if host not in self._allowed_hosts():
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "Forbidden Host header."})
                return
            query = urllib.parse.parse_qs(parsed.query, keep_blank_values=False)
            code = (query.get("code") or [""])[0]
            if not self.server.consume_bootstrap_code(code):
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "Invalid or expired launch code."})
                return

            cookie_val = f"sitaka_sid={self.server.session_cookie}; HttpOnly; SameSite=Strict; Path=/"
            fetch_site = (self.headers.get("Sec-Fetch-Site") or "").strip().lower()
            if fetch_site == "cross-site":
                # POSIX --app=file:// redirect arrives as cross-site; finish with a same-origin hop
                # so SameSite=Strict cookies and Sec-Fetch-Site: same-origin hold on GET /.
                hop_body = (
                    b'<!DOCTYPE html><html><head><meta charset="utf-8">'
                    b'<meta http-equiv="refresh" content="0;url=/">'
                    b'<script>window.location.replace("/");</script>'
                    b"</head><body></body></html>\n"
                )
                self.send_response(HTTPStatus.OK)
                self._send_security_headers()
                self.send_header("Set-Cookie", cookie_val)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(hop_body)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(hop_body)
                return

            self.send_response(HTTPStatus.SEE_OTHER)
            self._send_security_headers()
            self.send_header("Set-Cookie", cookie_val)
            self.send_header("Location", "/")
            self.send_header("Content-Length", "0")
            self.send_header("Connection", "close")
            self.end_headers()
            return

        err = self._check_host_and_fetch_site(check_origin=False)
        if err:
            self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": err})
            return

        if path == "/":
            if not self._has_valid_session_cookie():
                self._send_json(
                    HTTPStatus.FORBIDDEN,
                    {"ok": False, "error": "Session not initialized. Open the one-time /launch URL."},
                )
                return
            body = self.server.rendered_html().encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self._send_security_headers()
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)
            return

        if path == "/favicon.ico":
            self.send_response(HTTPStatus.NO_CONTENT)
            self._send_security_headers()
            self.send_header("Content-Length", "0")
            self.send_header("Connection", "close")
            self.end_headers()
            return

        if path == "/api/events":
            if not self._has_valid_session_cookie() or not self._has_valid_header_token():
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "Missing or invalid session token."})
                return

            self.send_response(HTTPStatus.OK)
            self._send_security_headers()
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Connection", "close")
            self.end_headers()

            self.server.client_connected()
            try:
                self.wfile.write(b": connected\n\n")
                self.wfile.flush()
                while not self.server.stop_event.wait(self.server.sse_keepalive_seconds):
                    self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                pass
            finally:
                self.server.client_disconnected()
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Not found."})

    def do_POST(self) -> None:  # noqa: N802
        err = self._check_host_and_fetch_site(check_origin=True)
        if err:
            self._drain_request_body()
            self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": err})
            return

        path = urllib.parse.urlsplit(self.path).path

        if not self._has_valid_session_cookie():
            self._drain_request_body()
            self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "Missing or invalid session cookie."})
            return

        if path == "/api/closing":
            body, read_err = self._read_json_body()
            if read_err:
                self._send_json(read_err[0], {"ok": False, "error": read_err[1]})
                return
            assert body is not None
            body_token = str(body.get("token") or "").strip()
            token_ok = self._has_valid_header_token() or (
                bool(body_token) and secrets.compare_digest(body_token, self.server.token)
            )
            if not token_ok:
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "Missing or invalid session token."})
                return
            self.server.note_closing()
            self._send_json(HTTPStatus.OK, {"ok": True})
            return

        if not self._has_valid_header_token():
            self._drain_request_body()
            self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "Missing or invalid session token."})
            return

        if path == "/api/shutdown":
            self._send_json(HTTPStatus.OK, {"ok": True})
            self.wfile.flush()
            self.server.request_shutdown()
            return

        body, read_err = self._read_json_body()
        if read_err:
            self._send_json(read_err[0], {"ok": False, "error": read_err[1]})
            return
        assert body is not None

        if path == "/api/open-url":
            raw_url = str(body.get("url") or "")
            safe_url = _validate_open_url(raw_url)
            if not safe_url:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "URL must be a valid http(s) address."})
                return
            try:
                opened = bool(webbrowser.open(safe_url))
            except Exception:  # noqa: BLE001
                opened = False
            self._send_json(HTTPStatus.OK, {"ok": True, "opened": opened})
            return

        if path == "/api/tool":
            name = str(body.get("name") or "").strip()
            raw_args = body.get("arguments")
            if raw_args is None:
                args: dict[str, Any] = {}
            elif isinstance(raw_args, dict):
                args = raw_args
            else:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Field 'arguments' must be an object."})
                return
            try:
                status, payload = _dispatch_wizard_tool(self.server, name, args)
            except Exception as exc:  # noqa: BLE001
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"ok": False, "error": redact_secrets(str(exc))},
                )
                return
            self._send_json(status, payload)
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Not found."})


def run_standalone_wizard(
    env_path: Optional[Path] = None,
    *,
    stage: Optional[int] = None,
    platforms: Optional[list[str]] = None,
    mcps: Optional[list[str]] = None,
    open_browser: bool = True,
    shutdown_grace_seconds: float = DEFAULT_SHUTDOWN_GRACE_SECONDS,
) -> int:
    """Start the standalone Setup Wizard HTTP server and open its desktop window."""
    initial_stage = STAGE_TO_TAB.get(stage) if stage is not None else None
    canonical_platforms = _parse_platforms(platforms) if platforms else []
    canonical_mcps = _parse_mcp_selection(mcps) if mcps else []

    server = StandaloneWizardServer(
        env_path=env_path,
        initial_stage=initial_stage,
        initial_platforms=canonical_platforms,
        initial_mcps=canonical_mcps,
        auto_shutdown=open_browser,
        shutdown_grace_seconds=shutdown_grace_seconds,
    )

    try:
        url = server.url
        if open_browser:
            target_url = server.create_posix_launcher_url() if os.name != "nt" else server.launch_url
            mode = launch_wizard_window(target_url)
            if mode == "app_mode":
                print(f"Sitaka Setup Wizard window opened at {url}", flush=True)
            elif mode == "browser":
                print(f"Sitaka Setup Wizard opened in your default browser at {url}", flush=True)
            else:
                print(f"Sitaka Setup Wizard running at {server.launch_url} (open this URL in your browser)", flush=True)
            print("Close the wizard window or press Ctrl+C to stop.", flush=True)
        else:
            print(f"Sitaka Setup Wizard running at {server.launch_url}", flush=True)
            print("Open this one-time URL in your browser. Click Close in the wizard or press Ctrl+C to stop.", flush=True)

        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        print("\nSitaka Setup Wizard stopped.")
        return 0
    finally:
        server.server_close()
    return 0
