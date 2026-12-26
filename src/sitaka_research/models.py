"""Normalized data models, canonical identifier normalizers, and provider metadata."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Literal, Optional
from urllib.parse import unquote

TierType = Literal["free", "free_key", "commercial"]
AccessModelType = Literal[
    "free_no_key",
    "free_personal_key",
    "freemium_key",
    "institutional_email_key",
    "paid_only",
]
ProviderStatusType = Literal["ok", "skipped_missing_key", "blocked", "error"]

_DOI_PREFIXES = (
    "https://doi.org/",
    "http://doi.org/",
    "https://dx.doi.org/",
    "http://dx.doi.org/",
    "doi.org/",
    "dx.doi.org/",
    "doi:",
)
_PMID_PREFIXES = (
    "https://pubmed.ncbi.nlm.nih.gov/",
    "http://pubmed.ncbi.nlm.nih.gov/",
    "pubmed.ncbi.nlm.nih.gov/",
    "pmid:",
    "pubmed:",
)
_PMCID_PREFIXES = (
    "https://pmc.ncbi.nlm.nih.gov/articles/",
    "http://pmc.ncbi.nlm.nih.gov/articles/",
    "https://www.ncbi.nlm.nih.gov/pmc/articles/",
    "http://www.ncbi.nlm.nih.gov/pmc/articles/",
    "pmc.ncbi.nlm.nih.gov/articles/",
    "pmcid:",
    "pmc:",
)
_ARXIV_PREFIXES = (
    "https://arxiv.org/abs/",
    "http://arxiv.org/abs/",
    "https://arxiv.org/pdf/",
    "http://arxiv.org/pdf/",
    "arxiv.org/abs/",
    "arxiv.org/pdf/",
    "arxiv:",
)

_DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")
_PMID_RE = re.compile(r"^\d+$")
_PMCID_RE = re.compile(r"^PMC\d+$")
_ARXIV_NEW_RE = re.compile(r"^(\d{4}\.\d{4,5})(v\d+)?$", re.IGNORECASE)
_ARXIV_OLD_RE = re.compile(r"^([a-z\-]+(?:\.[a-z\-]+)?/\d{7})(v\d+)?$", re.IGNORECASE)
_TITLE_PUNCT_RE = re.compile(r"[^\w\s]+", re.UNICODE)


def _clean_opt_str(value: Any) -> Optional[str]:
    if value is None or isinstance(value, bool):
        return None
    cleaned = str(value).strip()
    return cleaned or None


def _strip_prefixes(text: str, prefixes: tuple[str, ...]) -> str:
    cleaned = text.strip()
    changed = True
    while changed:
        changed = False
        lowered = cleaned.lower()
        for prefix in prefixes:
            if lowered.startswith(prefix):
                cleaned = cleaned[len(prefix) :].strip()
                changed = True
                break
    return cleaned


def normalize_doi(raw: Optional[str]) -> Optional[str]:
    """Return a canonical lowercase DOI (10.xxxx/...) or None if invalid."""
    if not raw or not isinstance(raw, str):
        return None
    cleaned = raw.strip()
    if len(cleaned) >= 2 and (
        (cleaned[0] == "<" and cleaned[-1] == ">")
        or (cleaned[0] == "(" and cleaned[-1] == ")")
        or (cleaned[0] == "[" and cleaned[-1] == "]")
    ):
        cleaned = cleaned[1:-1].strip()
    cleaned = _strip_prefixes(cleaned, _DOI_PREFIXES)
    cleaned = unquote(cleaned).strip()
    cleaned = cleaned.rstrip(".,;")
    while cleaned.endswith(")") and cleaned.count(")") > cleaned.count("("):
        cleaned = cleaned[:-1].rstrip(".,;")
    while cleaned.endswith("]") and cleaned.count("]") > cleaned.count("["):
        cleaned = cleaned[:-1].rstrip(".,;")
    cleaned = cleaned.lower()
    return cleaned if _DOI_RE.match(cleaned) else None


def normalize_pmid(raw: Any) -> Optional[str]:
    """Return a canonical numeric PubMed ID string or None if invalid."""
    text = _clean_opt_str(raw)
    if not text:
        return None
    cleaned = _strip_prefixes(text, _PMID_PREFIXES).strip("/")
    return cleaned if _PMID_RE.match(cleaned) else None


def normalize_pmcid(raw: Any) -> Optional[str]:
    """Return a canonical uppercase PubMed Central ID (PMC...) or None if invalid."""
    text = _clean_opt_str(raw)
    if not text:
        return None
    cleaned = _strip_prefixes(text, _PMCID_PREFIXES).strip("/")
    cleaned = cleaned.split("/", 1)[0].strip().upper()
    if _PMID_RE.match(cleaned):
        cleaned = f"PMC{cleaned}"
    return cleaned if _PMCID_RE.match(cleaned) else None


def normalize_arxiv_id(raw: Optional[str], *, strip_version: bool = True) -> Optional[str]:
    """Return a canonical arXiv ID (optionally stripping vN suffix) or None if invalid."""
    text = _clean_opt_str(raw)
    if not text:
        return None
    cleaned = _strip_prefixes(text, _ARXIV_PREFIXES).strip("/")
    if cleaned.lower().endswith(".pdf"):
        cleaned = cleaned[:-4].strip()
    match = _ARXIV_NEW_RE.match(cleaned) or _ARXIV_OLD_RE.match(cleaned)
    if not match:
        return None
    base, ver = match.group(1), match.group(2) or ""
    result = base if strip_version else f"{base}{ver}"
    return result.lower()


def normalize_title(raw: Optional[str]) -> str:
    """Return a lowercase, punctuation-insensitive, whitespace-collapsed title key."""
    if not raw or not isinstance(raw, str):
        return ""
    cleaned = _TITLE_PUNCT_RE.sub(" ", raw.lower())
    return " ".join(cleaned.split())


def _safe_optional_int(value: Any) -> Optional[int]:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    try:
        return int(str(value).strip())
    except (ValueError, TypeError):
        return None


def _safe_optional_bool(value: Any) -> Optional[bool]:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        low = value.strip().lower()
        if low in ("true", "1", "yes", "y"):
            return True
        if low in ("false", "0", "no", "n"):
            return False
    return None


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

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "tier": self.tier,
            "base_url": self.base_url,
            "env_vars": list(self.env_vars),
            "requires_key": self.requires_key,
            "recommends_email": self.recommends_email,
            "access_model": self.access_model,
            "requires_institutional_email": self.requires_institutional_email,
            "paid_branches": list(self.paid_branches),
            "mcp_template": self.mcp_template,
            "signup_url": self.signup_url,
            "description": self.description,
        }


_ISSN_RE = re.compile(r"(?<![0-9])([0-9]{4})-?([0-9]{3}[0-9Xx])(?![0-9])")


def normalize_issn(issn: Optional[str]) -> Optional[str]:
    """Normalize an ISSN to canonical NNNN-NNNX form, or None if invalid."""
    cleaned = _clean_opt_str(issn)
    if not cleaned:
        return None
    match = _ISSN_RE.fullmatch(cleaned)
    return f"{match.group(1)}-{match.group(2).upper()}" if match else None


@dataclass
class PaperRecord:
    """Normalized scholarly publication record with cross-provider provenance."""

    title: str
    provider: str
    authors: list[str] = field(default_factory=list)
    year: Optional[int] = None
    doi: Optional[str] = None
    venue: Optional[str] = None
    issn: Optional[str] = None
    issns: list[str] = field(default_factory=list)
    abstract: Optional[str] = None
    url: Optional[str] = None
    pdf_url: Optional[str] = None
    citations: Optional[int] = None
    open_access: bool = False
    pmid: Optional[str] = None
    pmcid: Optional[str] = None
    arxiv_id: Optional[str] = None
    volume: Optional[str] = None
    issue: Optional[str] = None
    pages: Optional[str] = None
    publisher: Optional[str] = None
    publication_type: Optional[str] = None
    is_retracted: Optional[bool] = None
    sources: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.title = str(self.title).strip() if self.title is not None else ""
        self.provider = str(self.provider).strip() if self.provider is not None else ""
        self.authors = [str(a).strip() for a in (self.authors or []) if str(a).strip()]
        self.doi = _clean_opt_str(self.doi)
        self.venue = _clean_opt_str(self.venue)
        self.issn = _clean_opt_str(self.issn)
        ordered_issns: list[str] = []
        for raw in [self.issn, *(self.issns or [])]:
            norm = normalize_issn(raw) if isinstance(raw, str) else None
            if norm and norm not in ordered_issns:
                ordered_issns.append(norm)
        self.issns = ordered_issns
        if self.issn is None and ordered_issns:
            self.issn = ordered_issns[0]
        self.abstract = _clean_opt_str(self.abstract)
        self.url = _clean_opt_str(self.url)
        self.pdf_url = _clean_opt_str(self.pdf_url)
        self.pmid = _clean_opt_str(self.pmid)
        self.pmcid = _clean_opt_str(self.pmcid)
        self.arxiv_id = _clean_opt_str(self.arxiv_id)
        self.volume = _clean_opt_str(self.volume)
        self.issue = _clean_opt_str(self.issue)
        self.pages = _clean_opt_str(self.pages)
        self.publisher = _clean_opt_str(self.publisher)
        self.publication_type = _clean_opt_str(self.publication_type)

        ordered_sources: list[str] = []
        if self.provider:
            ordered_sources.append(self.provider)
        for src in self.sources or []:
            cleaned = str(src).strip()
            if cleaned and cleaned not in ordered_sources:
                ordered_sources.append(cleaned)
        self.sources = ordered_sources

    def add_source(self, provider_id: str) -> None:
        """Idempotently record a corroborating or enriching provider ID."""
        cleaned = str(provider_id).strip()
        if cleaned and cleaned not in self.sources:
            self.sources.append(cleaned)

    def normalized_doi(self) -> Optional[str]:
        return normalize_doi(self.doi)

    def normalized_issn(self) -> Optional[str]:
        return normalize_issn(self.issn)

    def normalized_issns(self) -> list[str]:
        ordered: list[str] = []
        for raw in [self.issn, *(self.issns or [])]:
            norm = normalize_issn(raw) if isinstance(raw, str) else None
            if norm and norm not in ordered:
                ordered.append(norm)
        return ordered

    def normalized_pmid(self) -> Optional[str]:
        return normalize_pmid(self.pmid)

    def normalized_pmcid(self) -> Optional[str]:
        return normalize_pmcid(self.pmcid)

    def normalized_arxiv_id(self, *, strip_version: bool = True) -> Optional[str]:
        return normalize_arxiv_id(self.arxiv_id, strip_version=strip_version)

    def normalized_title(self) -> str:
        return normalize_title(self.title)

    def merge_with(self, other: PaperRecord) -> PaperRecord:
        """Return a new PaperRecord combining metadata from self and a duplicate record."""
        if not self.authors:
            merged_authors = list(other.authors)
        elif not other.authors:
            merged_authors = list(self.authors)
        elif len(other.authors) > len(self.authors):
            merged_authors = list(other.authors)
        elif len(other.authors) == len(self.authors) and sum(len(a) for a in other.authors) > sum(
            len(a) for a in self.authors
        ):
            merged_authors = list(other.authors)
        else:
            merged_authors = list(self.authors)

        if not self.abstract:
            merged_abstract = other.abstract
        elif other.abstract and len(other.abstract) > len(self.abstract):
            merged_abstract = other.abstract
        else:
            merged_abstract = self.abstract

        if self.citations is not None and other.citations is not None:
            merged_citations: Optional[int] = max(self.citations, other.citations)
        else:
            merged_citations = self.citations if self.citations is not None else other.citations

        if self.is_retracted is True or other.is_retracted is True:
            merged_retracted: Optional[bool] = True
        elif self.is_retracted is False or other.is_retracted is False:
            merged_retracted = False
        else:
            merged_retracted = None

        merged_sources: list[str] = []
        for src in (*self.sources, *other.sources):
            if src and src not in merged_sources:
                merged_sources.append(src)

        merged_issns = list(dict.fromkeys([*self.normalized_issns(), *other.normalized_issns()]))
        return PaperRecord(
            title=self.title or other.title,
            provider=self.provider or other.provider,
            authors=merged_authors,
            year=self.year if self.year is not None else other.year,
            doi=self.doi if self.normalized_doi() else (other.doi if other.normalized_doi() else (self.doi or other.doi)),
            venue=self.venue or other.venue,
            issn=self.issn if self.normalized_issn() else (other.issn if other.normalized_issn() else (self.issn or other.issn)),
            issns=merged_issns,
            abstract=merged_abstract,
            url=self.url or other.url,
            pdf_url=self.pdf_url or other.pdf_url,
            citations=merged_citations,
            open_access=bool(self.open_access or other.open_access),
            pmid=self.pmid if self.normalized_pmid() else (other.pmid if other.normalized_pmid() else (self.pmid or other.pmid)),
            pmcid=self.pmcid if self.normalized_pmcid() else (other.pmcid if other.normalized_pmcid() else (self.pmcid or other.pmcid)),
            arxiv_id=(
                self.arxiv_id
                if self.normalized_arxiv_id()
                else (other.arxiv_id if other.normalized_arxiv_id() else (self.arxiv_id or other.arxiv_id))
            ),
            volume=self.volume or other.volume,
            issue=self.issue or other.issue,
            pages=self.pages or other.pages,
            publisher=self.publisher or other.publisher,
            publication_type=self.publication_type or other.publication_type,
            is_retracted=merged_retracted,
            sources=merged_sources,
        )

    def to_dict(self, *, compact: bool = False) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "title": self.title,
            "authors": list(self.authors),
            "year": self.year,
            "doi": self.normalized_doi(),
            "venue": self.venue,
            "abstract": self.abstract,
            "url": self.url,
            "pdf_url": self.pdf_url,
            "citations": self.citations,
            "open_access": self.open_access,
            "provider": self.provider,
            "sources": list(self.sources),
        }
        extended: dict[str, Any] = {
            "issn": self.normalized_issn(),
            "issns": self.normalized_issns(),
            "pmid": self.normalized_pmid(),
            "pmcid": self.normalized_pmcid(),
            "arxiv_id": self.normalized_arxiv_id(),
            "volume": self.volume,
            "issue": self.issue,
            "pages": self.pages,
            "publisher": self.publisher,
            "publication_type": self.publication_type,
            "is_retracted": self.is_retracted,
        }
        if compact:
            for key, value in extended.items():
                if value is not None and value != []:
                    payload[key] = value
        else:
            payload.update(extended)
        return payload

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PaperRecord:
        """Reconstruct a PaperRecord from a full, compact, or legacy 11-key dict."""
        raw_authors = data.get("authors")
        authors = [str(a) for a in raw_authors] if isinstance(raw_authors, list) else []
        raw_sources = data.get("sources")
        sources = [str(s) for s in raw_sources] if isinstance(raw_sources, list) else []
        raw_issns = data.get("issns")
        issns = [str(i) for i in raw_issns] if isinstance(raw_issns, list) else []
        return cls(
            title=str(data.get("title") or ""),
            provider=str(data.get("provider") or ""),
            authors=authors,
            year=_safe_optional_int(data.get("year")),
            doi=_clean_opt_str(data.get("doi")),
            venue=_clean_opt_str(data.get("venue")),
            issn=_clean_opt_str(data.get("issn")),
            issns=issns,
            abstract=_clean_opt_str(data.get("abstract")),
            url=_clean_opt_str(data.get("url")),
            pdf_url=_clean_opt_str(data.get("pdf_url")),
            citations=_safe_optional_int(data.get("citations")),
            open_access=bool(data.get("open_access", False)),
            pmid=_clean_opt_str(data.get("pmid")),
            pmcid=_clean_opt_str(data.get("pmcid")),
            arxiv_id=_clean_opt_str(data.get("arxiv_id")),
            volume=_clean_opt_str(data.get("volume")),
            issue=_clean_opt_str(data.get("issue")),
            pages=_clean_opt_str(data.get("pages")),
            publisher=_clean_opt_str(data.get("publisher")),
            publication_type=_clean_opt_str(data.get("publication_type")),
            is_retracted=_safe_optional_bool(data.get("is_retracted")),
            sources=sources,
        )


@dataclass
class ProviderSearchResult:
    """Result envelope returned by a single provider."""

    provider_id: str
    status: ProviderStatusType
    papers: list[PaperRecord] = field(default_factory=list)
    message: str = ""
    elapsed_ms: Optional[float] = None
    http_status: Optional[int] = None
    error_type: Optional[str] = None

    def to_summary_dict(self) -> dict[str, Any]:
        summary: dict[str, Any] = {
            "provider": self.provider_id,
            "status": self.status,
            "count": len(self.papers),
            "message": self.message,
        }
        if self.elapsed_ms is not None:
            summary["elapsed_ms"] = round(self.elapsed_ms, 1)
        if self.http_status is not None:
            summary["http_status"] = self.http_status
        if self.error_type is not None:
            summary["error_type"] = self.error_type
        return summary
