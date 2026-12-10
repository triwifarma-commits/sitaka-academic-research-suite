"""Central registry and async router for all 25 academic providers."""

from __future__ import annotations

import asyncio
from typing import Iterable, Optional

import httpx

from ..config import PROVIDER_SPECS_BY_ID, get_tier_mode
from ..models import PaperRecord, ProviderSearchResult
from .base import BaseProvider
from .free_providers import (
    ArxivProvider,
    BioRxivProvider,
    CrossrefProvider,
    DataCiteProvider,
    DBLPProvider,
    DOAJProvider,
    ERICProvider,
    EuropePMCProvider,
    HALProvider,
    OpenAIREProvider,
    OpenAlexProvider,
    OpenCitationsProvider,
    PLOSProvider,
    PubMedCentralProvider,
    UnpaywallProvider,
    ZenodoProvider,
)
from .keyed_providers import (
    COREProvider,
    GoogleScholarSerpAPIProvider,
    IEEEXploreProvider,
    NASAADSProvider,
    PubMedProvider,
    ScopusProvider,
    SemanticScholarProvider,
    SpringerNatureProvider,
    WebOfScienceProvider,
)


_PROVIDER_CLASSES: dict[str, type[BaseProvider]] = {
    "openalex": OpenAlexProvider,
    "crossref": CrossrefProvider,
    "arxiv": ArxivProvider,
    "unpaywall": UnpaywallProvider,
    "europe_pmc": EuropePMCProvider,
    "doaj": DOAJProvider,
    "dblp": DBLPProvider,
    "openaire": OpenAIREProvider,
    "eric": ERICProvider,
    "hal": HALProvider,
    "zenodo": ZenodoProvider,
    "biorxiv": BioRxivProvider,
    "semantic_scholar": SemanticScholarProvider,
    "pubmed": PubMedProvider,
    "core": COREProvider,
    "nasa_ads": NASAADSProvider,
    "scopus": ScopusProvider,
    "springer_nature": SpringerNatureProvider,
    "ieee_xplore": IEEEXploreProvider,
    "google_scholar": GoogleScholarSerpAPIProvider,
    "web_of_science": WebOfScienceProvider,
    "datacite": DataCiteProvider,
    "plos": PLOSProvider,
    "pmc": PubMedCentralProvider,
    "opencitations": OpenCitationsProvider,
}

PROVIDERS: dict[str, BaseProvider] = {
    pid: cls(PROVIDER_SPECS_BY_ID[pid]) for pid, cls in _PROVIDER_CLASSES.items()
}


def get_provider(provider_id: str) -> BaseProvider:
    if provider_id not in PROVIDERS:
        raise KeyError(f"Unknown provider: {provider_id}")
    return PROVIDERS[provider_id]


def list_provider_statuses() -> list[dict]:
    """Return status summary for all 20 providers."""
    rows = []
    for pid, provider in PROVIDERS.items():
        spec = provider.spec
        rows.append(
            {
                "id": pid,
                "name": spec.name,
                "tier": spec.tier,
                "access_model": spec.access_model,
                "requires_institutional_email": spec.requires_institutional_email,
                "paid_branches": list(spec.paid_branches),
                "mcp_template": spec.mcp_template,
                "status": provider.status(),
                "env_vars": list(spec.env_vars),
                "signup_url": spec.signup_url,
            }
        )
    return rows


def deduplicate_papers(papers: Iterable[PaperRecord]) -> list[PaperRecord]:
    """Deduplicate papers by normalized DOI first, then normalized title."""
    seen_dois: set[str] = set()
    seen_titles: set[str] = set()
    unique: list[PaperRecord] = []
    for p in papers:
        doi = p.normalized_doi()
        norm_title = " ".join(p.title.lower().split())
        if doi and doi in seen_dois:
            continue
        if norm_title and norm_title in seen_titles:
            continue
        if doi:
            seen_dois.add(doi)
        if norm_title:
            seen_titles.add(norm_title)
        unique.append(p)
    return unique


_PHASE2_ENRICHERS = {"unpaywall", "opencitations"}


async def _enrich_unpaywall(
    provider: BaseProvider, unique_papers: list[PaperRecord], client: httpx.AsyncClient
) -> ProviderSearchResult:
    if not provider.is_configured():
        return ProviderSearchResult(
            provider_id="unpaywall",
            status="skipped_missing_key",
            message=provider.missing_key_hint(),
        )
    targets = [p for p in unique_papers if p.normalized_doi() and not p.pdf_url][:10]
    if not targets:
        return ProviderSearchResult(
            provider_id="unpaywall",
            status="ok",
            message="DOI->PDF enricher (no DOIs missing PDF to enrich).",
        )
    resolved = await asyncio.gather(
        *[provider.resolve_doi(p.normalized_doi() or "", client) for p in targets],  # type: ignore[attr-defined]
        return_exceptions=True,
    )
    enriched = 0
    for paper, pdf_or_err in zip(targets, resolved):
        if isinstance(pdf_or_err, str) and pdf_or_err:
            paper.pdf_url = pdf_or_err
            paper.open_access = True
            enriched += 1
    return ProviderSearchResult(
        provider_id="unpaywall",
        status="ok",
        message=f"DOI->PDF enricher (resolved {enriched}/{len(targets)} OA PDFs).",
    )


async def _enrich_opencitations(
    provider: BaseProvider, unique_papers: list[PaperRecord], client: httpx.AsyncClient
) -> ProviderSearchResult:
    targets = [p for p in unique_papers if p.normalized_doi() and p.citations is None][:10]
    if not targets:
        return ProviderSearchResult(
            provider_id="opencitations",
            status="ok",
            message="DOI->Citation enricher (no DOIs missing citation count).",
        )
    resolved = await asyncio.gather(
        *[provider.resolve_citations(p.normalized_doi() or "", client) for p in targets],  # type: ignore[attr-defined]
        return_exceptions=True,
    )
    enriched = 0
    for paper, count_or_err in zip(targets, resolved):
        if isinstance(count_or_err, int):
            paper.citations = count_or_err
            enriched += 1
    return ProviderSearchResult(
        provider_id="opencitations",
        status="ok",
        message=f"DOI->Citation enricher (resolved {enriched}/{len(targets)} counts).",
    )


async def search_all(
    query: str,
    limit_per_provider: int = 5,
    provider_ids: Optional[list[str]] = None,
    tier_mode: Optional[str] = None,
) -> tuple[list[PaperRecord], list[ProviderSearchResult]]:
    """Query Phase-1 providers concurrently, deduplicate, then run Phase-2 DOI enrichers."""
    selected_ids = provider_ids or list(PROVIDERS.keys())
    selected = [get_provider(pid) for pid in selected_ids]
    effective_tier = get_tier_mode(tier_mode)

    phase1_providers = [p for p in selected if p.spec.id not in _PHASE2_ENRICHERS]
    unpaywall_provider = next((p for p in selected if p.spec.id == "unpaywall"), None)
    opencitations_provider = next((p for p in selected if p.spec.id == "opencitations"), None)

    async def _run_provider(p: BaseProvider, client: httpx.AsyncClient) -> ProviderSearchResult:
        if effective_tier == "free" and p.spec.tier != "free":
            return ProviderSearchResult(
                provider_id=p.spec.id,
                status="skipped_missing_key",
                message="Skipped in tier mode 'free' (requires API key / commercial tier).",
            )
        return await p.safe_search(query=query, limit=limit_per_provider, client=client)

    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        results = list(await asyncio.gather(*[_run_provider(p, client) for p in phase1_providers]))
        all_papers = [paper for res in results for paper in res.papers]
        unique_papers = deduplicate_papers(all_papers)

        phase2_tasks = []
        if unpaywall_provider is not None:
            phase2_tasks.append(_enrich_unpaywall(unpaywall_provider, unique_papers, client))
        if opencitations_provider is not None:
            phase2_tasks.append(_enrich_opencitations(opencitations_provider, unique_papers, client))
        if phase2_tasks:
            results.extend(await asyncio.gather(*phase2_tasks))

    return unique_papers, results
