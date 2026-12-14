"""Shared async HTTP retry, timeout, User-Agent, and loop-safe locking helpers."""

from __future__ import annotations

import asyncio
import datetime
import weakref
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

TRANSIENT_HTTP_ERRORS: tuple[type[BaseException], ...] = (
    httpx.TimeoutException,
    httpx.ConnectError,
    httpx.RemoteProtocolError,
)
DEFAULT_RETRY_STATUSES: tuple[int, ...] = (429, 503)
DEFAULT_USER_AGENT = "SitakaResearch/1.0"


class LoopBoundLock:
    """Async lock scoped per running event loop for singleton provider instances."""

    def __init__(self) -> None:
        self._locks: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Lock] = (
            weakref.WeakKeyDictionary()
        )

    def get(self) -> asyncio.Lock:
        loop = asyncio.get_running_loop()
        lock = self._locks.get(loop)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[loop] = lock
        return lock

    async def __aenter__(self) -> asyncio.Lock:
        lock = self.get()
        await lock.acquire()
        return lock

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.get().release()


def build_user_agent(contact_email: str | None = None, *, extra: str | None = None) -> str:
    """Build a consistent Sitaka User-Agent string with optional contact email or URL."""
    parts: list[str] = []
    if contact_email and contact_email.strip():
        parts.append(f"mailto:{contact_email.strip()}")
    if extra and extra.strip():
        parts.append(extra.strip())
    if parts:
        return f"{DEFAULT_USER_AGENT} ({'; '.join(parts)})"
    return DEFAULT_USER_AGENT


def parse_retry_after(value: str | None) -> float | None:
    """Parse an HTTP Retry-After header (numeric seconds or RFC 7231 HTTP-date)."""
    if not value or not isinstance(value, str):
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    try:
        return max(0.0, float(cleaned))
    except ValueError:
        pass
    try:
        dt = parsedate_to_datetime(cleaned)
    except (TypeError, ValueError, IndexError):
        return None
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    delta = (dt - datetime.datetime.now(datetime.timezone.utc)).total_seconds()
    return max(0.0, delta)


async def request_with_retry(
    client: httpx.AsyncClient,
    url: str,
    *,
    method: str = "GET",
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    data: dict[str, Any] | None = None,
    json_body: Any | None = None,
    auth: tuple[str, str] | None = None,
    timeout: float | None = None,
    max_retries: int = 1,
    retry_delay: float = 1.5,
    max_wait: float = 6.0,
    retry_statuses: tuple[int, ...] = DEFAULT_RETRY_STATUSES,
    allow_statuses: tuple[int, ...] = (),
    raise_for_status: bool = True,
) -> httpx.Response:
    """Execute an async HTTP request with bounded Retry-After backoff on 429/503 and transient errors."""
    attempts = max(0, int(max_retries))
    req_kwargs: dict[str, Any] = {}
    if params is not None:
        req_kwargs["params"] = params
    if headers is not None:
        req_kwargs["headers"] = headers
    if data is not None:
        req_kwargs["data"] = data
    if json_body is not None:
        req_kwargs["json"] = json_body
    if auth is not None:
        req_kwargs["auth"] = auth
    if timeout is not None:
        req_kwargs["timeout"] = timeout

    resp: httpx.Response | None = None
    for attempt in range(attempts + 1):
        try:
            resp = await client.request(method, url, **req_kwargs)
        except TRANSIENT_HTTP_ERRORS:
            if attempt >= attempts:
                raise
            wait_s = retry_delay * (attempt + 1)
            if wait_s > 0:
                await asyncio.sleep(min(wait_s, max_wait))
            continue

        if resp.status_code in allow_statuses:
            return resp

        if resp.status_code in retry_statuses and attempt < attempts:
            retry_after = parse_retry_after(resp.headers.get("Retry-After"))
            base_wait = retry_delay * (attempt + 1)
            wait_s = max(retry_after, base_wait) if retry_after is not None else base_wait
            if wait_s > 0:
                await asyncio.sleep(min(wait_s, max_wait))
            continue

        if raise_for_status:
            resp.raise_for_status()
        return resp

    assert resp is not None
    return resp
