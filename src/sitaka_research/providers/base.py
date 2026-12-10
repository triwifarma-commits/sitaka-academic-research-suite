"""Base class for all 20 Sitaka academic providers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional

import httpx

from ..config import get_env
from ..models import PaperRecord, ProviderSearchResult, ProviderSpec


class ProviderBlockedError(RuntimeError):
    """Raised when a public endpoint gates requests behind an anti-bot or CAPTCHA wall."""


class BaseProvider(ABC):
    """Abstract base class for an academic search provider."""

    spec: ProviderSpec

    def __init__(self, spec: ProviderSpec, timeout: float = 20.0) -> None:
        self.spec = spec
        self.timeout = timeout

    def primary_key(self) -> str:
        """Return the first configured env value for this provider."""
        for var in self.spec.env_vars:
            val = get_env(var)
            if val:
                return val
        return ""

    def status(self) -> str:
        """Return configuration status: READY, NEEDS_EMAIL, or NEEDS_API_KEY."""
        if self.spec.id == "semantic_scholar" and get_env("SEMANTIC_SCHOLAR_MODE", "auto").lower() == "key":
            return "READY" if self.primary_key() else "NEEDS_API_KEY"
        if self.spec.id == "crossref" and get_env("CROSSREF_MODE", "auto").lower() == "plus":
            return "READY" if get_env("CROSSREF_PLUS_API_KEY") else "NEEDS_API_KEY"
        if self.spec.requires_key:
            return "READY" if self.primary_key() else "NEEDS_API_KEY"
        if self.spec.recommends_email:
            return "READY" if self.primary_key() else "NEEDS_EMAIL"
        return "READY"

    def is_configured(self) -> bool:
        """Return True if the provider can execute searches right now."""
        if self.spec.id == "semantic_scholar" and get_env("SEMANTIC_SCHOLAR_MODE", "auto").lower() == "key":
            return bool(self.primary_key())
        if self.spec.id == "crossref" and get_env("CROSSREF_MODE", "auto").lower() == "plus":
            return bool(get_env("CROSSREF_PLUS_API_KEY"))
        if self.spec.requires_key:
            return bool(self.primary_key())
        if self.spec.id == "unpaywall":
            return bool(self.primary_key())
        return True

    def missing_key_hint(self) -> str:
        vars_str = ", ".join(self.spec.env_vars) if self.spec.env_vars else "none"
        return (
            f"Missing credentials ({vars_str}) for {self.spec.name}. "
            f"Get your key at: {self.spec.signup_url}"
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
        try:
            if client is not None:
                papers = await self.search(query=query, limit=limit, client=client)
            else:
                async with httpx.AsyncClient(timeout=self.timeout) as local_client:
                    papers = await self.search(query=query, limit=limit, client=local_client)
            return ProviderSearchResult(
                provider_id=self.spec.id,
                status="ok",
                papers=papers[:limit],
            )
        except ProviderBlockedError as exc:
            return ProviderSearchResult(
                provider_id=self.spec.id,
                status="blocked",
                message=str(exc),
            )
        except Exception as exc:  # noqa: BLE001
            return ProviderSearchResult(
                provider_id=self.spec.id,
                status="error",
                message=f"{type(exc).__name__}: {exc}",
            )

    @abstractmethod
    async def search(
        self, query: str, limit: int, client: httpx.AsyncClient
    ) -> list[PaperRecord]:
        """Execute provider-specific HTTP query and return normalized PaperRecords."""
