"""Normalized data models for academic papers and provider metadata."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Optional


TierType = Literal["free", "free_key", "commercial"]
AccessModelType = Literal[
    "free_no_key",
    "free_personal_key",
    "freemium_key",
    "institutional_email_key",
    "paid_only",
]


@dataclass(frozen=True)
class ProviderSpec:
    """Static metadata describing an academic search provider."""

    id: str
    name: str
    tier: TierType
    base_url: str
    env_vars: tuple[str, ...] = ()
    requires_key: bool = False
    recommends_email: bool = False
    access_model: AccessModelType = "free_no_key"
    requires_institutional_email: bool = False
    paid_branches: tuple[str, ...] = ()
    mcp_template: str = ""
    signup_url: str = ""
    description: str = ""


@dataclass
class PaperRecord:
    """Normalized scholarly publication record."""

    title: str
    provider: str
    authors: list[str] = field(default_factory=list)
    year: Optional[int] = None
    doi: Optional[str] = None
    venue: Optional[str] = None
    abstract: Optional[str] = None
    url: Optional[str] = None
    pdf_url: Optional[str] = None
    citations: Optional[int] = None
    open_access: bool = False

    def normalized_doi(self) -> Optional[str]:
        if not self.doi:
            return None
        cleaned = self.doi.strip().lower()
        for prefix in ("https://doi.org/", "http://doi.org/", "doi:"):
            if cleaned.startswith(prefix):
                cleaned = cleaned[len(prefix) :]
        return cleaned.strip() or None

    def to_dict(self) -> dict:
        return {
            "title": self.title,
            "authors": self.authors,
            "year": self.year,
            "doi": self.normalized_doi(),
            "venue": self.venue,
            "abstract": self.abstract,
            "url": self.url,
            "pdf_url": self.pdf_url,
            "citations": self.citations,
            "open_access": self.open_access,
            "provider": self.provider,
        }


@dataclass
class ProviderSearchResult:
    """Result envelope returned by a single provider."""

    provider_id: str
    status: Literal["ok", "skipped_missing_key", "blocked", "error"]
    papers: list[PaperRecord] = field(default_factory=list)
    message: str = ""
