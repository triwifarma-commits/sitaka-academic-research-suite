"""Base classes for all 25 Sitaka academic providers and Phase-2 DOI enrichers."""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from typing import Any, Optional

import httpx

from ..config import get_env, redact_secrets
from ..models import PaperRecord, ProviderSearchResult, ProviderSpec
from .http import DEFAULT_RETRY_STATUSES, request_with_retry


class ProviderBlockedError(RuntimeError):
    """Raised when a public endpoint gates requests behind an anti-bot or CAPTCHA wall."""

    def __init__(self, message: str, *, http_status: Optional[int] = None) -> None:
        super().__init__(message)
        self.http_status = http_status


class BaseProvider(ABC):
    """Abstract base class for an academic search provider."""

    spec: ProviderSpec
    default_timeout: float = 20.0
    max_retries: int = 1
    retry_delay: float = 1.5
    retry_max_wait: float = 6.0
    retry_statuses: tuple[int, ...] = DEFAULT_RETRY_STATUSES

    def __init__(self, spec: ProviderSpec, timeout: Optional[float] = None) -> None:
        self.spec = spec
        self.timeout = self.default_timeout if timeout is None else timeout

    def primary_key(self) -> str:
        """Return the first configured env value for this provider."""
        for var in self.spec.env_vars:
            val = get_env(var)
            if val:
                return val
        return ""

    def status(self) -> str:
        """Return configuration status: READY, NEEDS_EMAIL, or NEEDS_API_KEY."""
        if self.spec.requires_key:
            return "READY" if self.primary_key() else "NEEDS_API_KEY"
        if self.spec.recommends_email:
            return "READY" if self.primary_key() else "NEEDS_EMAIL"
        return "READY"

    def is_configured(self) -> bool:
        """Return True if the provider can execute searches right now."""
        if self.spec.requires_key:
            return bool(self.primary_key())
        return True

    def missing_key_hint(self) -> str:
        vars_str = ", ".join(self.spec.env_vars) if self.spec.env_vars else "none"
        return (
            f"Missing credentials ({vars_str}) for {self.spec.name}. "
            f"Get your key at: {self.spec.signup_url}"
        )

    async def _get(
        self,
        client: httpx.AsyncClient,
        url: str,
        *,
        params: Optional[dict[str, Any]] = None,
        headers: Optional[dict[str, str]] = None,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
        retry_delay: Optional[float] = None,
        max_wait: Optional[float] = None,
        retry_statuses: Optional[tuple[int, ...]] = None,
        allow_statuses: tuple[int, ...] = (),
        raise_for_status: bool = True,
    ) -> httpx.Response:
        """Execute a GET request honoring this provider's timeout and retry configuration."""
        return await request_with_retry(
            client,
            url,
            method="GET",
            params=params,
            headers=headers,
            timeout=self.timeout if timeout is None else timeout,
            max_retries=self.max_retries if max_retries is None else max_retries,
            retry_delay=self.retry_delay if retry_delay is None else retry_delay,
            max_wait=self.retry_max_wait if max_wait is None else max_wait,
            retry_statuses=self.retry_statuses if retry_statuses is None else retry_statuses,
            allow_statuses=allow_statuses,
            raise_for_status=raise_for_status,
        )

    async def safe_search(
        self, query: str, limit: int = 5, client: Optional[httpx.AsyncClient] = None
    ) -> ProviderSearchResult:
        """Run search with credential check and uniform error handling."""
        if not self.is_configured():
            return ProviderSearchResult(
                provider_id=self.spec.id,
                status="skipped_missing_key",
                message=self.missing_key_hint(),
            )
        start = time.perf_counter()
        try:
            if client is not None:
                papers = await self.search(query=query, limit=limit, client=client)
            else:
                async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=True) as local_client:
                    papers = await self.search(query=query, limit=limit, client=local_client)
            elapsed_ms = round((time.perf_counter() - start) * 1000.0, 1)
            return ProviderSearchResult(
                provider_id=self.spec.id,
                status="ok",
                papers=papers[:limit],
                elapsed_ms=elapsed_ms,
            )
        except ProviderBlockedError as exc:
            elapsed_ms = round((time.perf_counter() - start) * 1000.0, 1)
            return ProviderSearchResult(
                provider_id=self.spec.id,
                status="blocked",
                message=redact_secrets(str(exc), self.primary_key()),
                elapsed_ms=elapsed_ms,
                http_status=exc.http_status,
                error_type=type(exc).__name__,
            )
        except Exception as exc:  # noqa: BLE001
            elapsed_ms = round((time.perf_counter() - start) * 1000.0, 1)
            http_status = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
            return ProviderSearchResult(
                provider_id=self.spec.id,
                status="error",
                message=redact_secrets(f"{type(exc).__name__}: {exc}", self.primary_key()),
                elapsed_ms=elapsed_ms,
                http_status=http_status,
                error_type=type(exc).__name__,
            )

    @abstractmethod
    async def search(
        self, query: str, limit: int, client: httpx.AsyncClient
    ) -> list[PaperRecord]:
        """Execute provider-specific HTTP query and return normalized PaperRecords."""


class Phase2Enricher(BaseProvider, ABC):
    """Abstract base class for Phase-2 DOI enrichers run after Phase-1 deduplication."""

    max_enrichment_targets: int = 10
    enrichment_concurrency: int = 5

    @abstractmethod
    async def enrich_papers(
        self,
        papers: list[PaperRecord],
        client: httpx.AsyncClient,
    ) -> ProviderSearchResult:
        """Enrich deduplicated Phase-1 records in place and return a ProviderSearchResult."""
