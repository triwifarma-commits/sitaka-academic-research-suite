"""Lightweight, cached GitHub Releases update checker (zero new dependencies)."""

from __future__ import annotations

import json
import os
import re
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Optional

import httpx

from . import __version__

REPO_SLUG = "triwifarma-commits/sitaka-academic-research-suite"
GITHUB_LATEST_RELEASE_URL = f"https://api.github.com/repos/{REPO_SLUG}/releases/latest"
ALLOWED_RELEASE_URL_PREFIX = f"https://github.com/{REPO_SLUG}/releases/"
CACHE_TTL_SECONDS = 86400  # 24 hours
ERROR_BACKOFF_SECONDS = 3600  # 1 hour
REQUEST_TIMEOUT_SECONDS = 2.0

_SEMVER_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")
_OPT_OUT_VALUES = frozenset({"1", "true", "yes", "on"})
# Holds results only for cache paths that could not be written, so a read-only disk does not cause repeated requests.
_unwritable_cache: dict[Path, dict[str, Any]] = {}


def _is_opted_out() -> bool:
    raw = os.environ.get("SITAKA_NO_UPDATE_CHECK", "").strip().lower()
    return raw in _OPT_OUT_VALUES


def _default_cache_path() -> Path:
    override = os.environ.get("SITAKA_UPDATE_CACHE_PATH", "").strip()
    if override:
        return Path(override).expanduser()
    return Path.home() / ".config" / "sitaka-research" / "update_check.json"


def _parse_semver(version_str: str) -> Optional[tuple[int, int, int]]:
    match = _SEMVER_RE.match(version_str.strip())
    if not match:
        return None
    return (int(match.group(1)), int(match.group(2)), int(match.group(3)))


def _build_upgrade_command(latest_version: str) -> str:
    return f"uv tool install --force https://github.com/{REPO_SLUG}/archive/refs/tags/v{latest_version}.zip"


def _read_cache(path: Path) -> Optional[dict[str, Any]]:
    if path in _unwritable_cache:
        return _unwritable_cache[path]
    try:
        if not path.is_file():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _write_cache(path: Path, payload: dict[str, Any]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=".update_check_", suffix=".tmp", dir=str(path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, ensure_ascii=False)
            os.replace(tmp_name, path)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
        _unwritable_cache.pop(path, None)
    except Exception:
        # Never let cache I/O break CLI, MCP, or Setup Wizard.
        _unwritable_cache[path] = payload


def _build_result(
    *,
    current_version: str,
    latest_version: str,
    release_url: str,
    published_at: str,
    source: str,
) -> Optional[dict[str, Any]]:
    cur = _parse_semver(current_version)
    lat = _parse_semver(latest_version)
    if cur is None or lat is None:
        return None
    if not release_url.startswith(ALLOWED_RELEASE_URL_PREFIX):
        return None
    return {
        "current_version": current_version.lstrip("v"),
        "latest_version": latest_version.lstrip("v"),
        "update_available": lat > cur,
        "release_url": release_url,
        "published_at": published_at,
        "upgrade_command": _build_upgrade_command(latest_version.lstrip("v")),
        "source": source,
    }


def _fetch_latest_release(current_version: str, timeout: float) -> Optional[dict[str, str]]:
    """Return the validated latest release, or None on any failure or once `timeout` seconds have passed."""
    found: dict[str, str] = {}

    def fetch() -> None:
        try:
            resp = httpx.get(
                GITHUB_LATEST_RELEASE_URL,
                headers={
                    "Accept": "application/vnd.github+json",
                    "User-Agent": f"sitaka-academic-research-suite/{current_version}",
                },
                timeout=timeout,
                follow_redirects=False,
            )
            data = resp.json() if resp.status_code == 200 else None
        except Exception:
            return
        if not isinstance(data, dict):
            return
        parsed = _parse_semver(str(data.get("tag_name") or ""))
        html_url = str(data.get("html_url") or "").strip()
        if parsed is None or not html_url.startswith(ALLOWED_RELEASE_URL_PREFIX):
            return
        found.update(
            latest_version=".".join(map(str, parsed)),
            release_url=html_url,
            published_at=str(data.get("published_at") or "").strip(),
        )

    # httpx timeouts apply per phase and per read, so only a joined thread bounds the total wait.
    worker = threading.Thread(target=fetch, daemon=True)
    worker.start()
    worker.join(timeout)
    return found if found and not worker.is_alive() else None


def check_for_update(
    *,
    current_version: str = __version__,
    cache_path: Optional[Path] = None,
    timeout: float = REQUEST_TIMEOUT_SECONDS,
    now: Optional[float] = None,
) -> Optional[dict[str, Any]]:
    """Check GitHub Releases for a newer version with a 24h cache; when offline, use the last known release."""
    if _is_opted_out():
        return None

    target_cache = cache_path if cache_path is not None else _default_cache_path()
    ts = time.time() if now is None else now

    cached = _read_cache(target_cache) or {}
    release = {key: str(cached.get(key) or "").strip() for key in ("latest_version", "release_url", "published_at")}
    known = _build_result(current_version=current_version, source="cache", **release)

    checked_at = cached.get("checked_at")
    if isinstance(checked_at, (int, float)):
        failed = bool(cached.get("error"))
        max_age = ERROR_BACKOFF_SECONDS if failed else CACHE_TTL_SECONDS
        if 0 <= ts - checked_at < max_age and (failed or known is not None):
            return known

    latest = _fetch_latest_release(current_version, timeout)
    if latest is None:
        _write_cache(target_cache, {**(release if known else {}), "checked_at": ts, "error": True})
        return known
    _write_cache(target_cache, {**latest, "checked_at": ts, "error": False})
    return _build_result(current_version=current_version, source="live", **latest)
