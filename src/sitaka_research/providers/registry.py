"""Central registry and async router for all 25 academic providers."""

from __future__ import annotations

import asyncio
import platform
import shutil
from dataclasses import replace
from typing import Any, Iterable, Optional

import httpx

from ..config import PROVIDER_SPECS_BY_ID, get_branch_modes, get_env, get_tier_mode, load_env
from ..models import PaperRecord, ProviderSearchResult
from ..shamela import get_shamela_url
from ..supp_ai import resolve_data_dir
from .base import BaseProvider, Phase2Enricher
from .biomedical import (
    EuropePMCProvider,
    PLOSProvider,
    PubMedCentralProvider,
    PubMedProvider,
)
from .commercial import (
    COREProvider,
    GoogleScholarSerpAPIProvider,
    IEEEXploreProvider,
    NASAADSProvider,
    ScopusProvider,
    SemanticScholarProvider,
    SpringerNatureProvider,
    WebOfScienceProvider,
)
from .enrichers import OpenCitationsProvider, UnpaywallProvider
from .general import (
    CrossrefProvider,
    DataCiteProvider,
    DBLPProvider,
    DOAJProvider,
    OpenAlexProvider,
)
from .preprints import ArxivProvider, BioRxivProvider
from .repositories import (
    ERICProvider,
    HALProvider,
    OpenAIREProvider,
    ZenodoProvider,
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
    """Return status summary for all 25 providers."""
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


def _supp_ai_status() -> dict[str, Any]:
    raw_dir = get_env("SUPP_AI_DATA_DIR")
    if not raw_dir:
        return {"mode": "live_api", "data_dir": None}
    try:
        resolved = resolve_data_dir()
        return {"mode": "local_sqlite", "data_dir": str(resolved) if resolved else raw_dir}
    except FileNotFoundError as exc:
        return {"mode": "misconfigured", "data_dir": raw_dir, "error": str(exc)}


def collect_doctor_status() -> dict[str, Any]:
    """Build the canonical doctor diagnostics payload shared by CLI and MCP."""
    from .. import __version__

    env_path = load_env()
    rows = list_provider_statuses()
    ready = [r["id"] for r in rows if r["status"] == "READY"]
    needs_email = [{"id": r["id"], "env_vars": r["env_vars"]} for r in rows if r["status"] == "NEEDS_EMAIL"]
    needs_key = [
        {"id": r["id"], "env_vars": r["env_vars"], "signup_url": r["signup_url"]}
        for r in rows
        if r["status"] == "NEEDS_API_KEY"
    ]
    return {
        "env_path": str(env_path) if env_path else None,
        "ready_count": len(ready),
        "total_providers": len(rows),
        "ready_providers": ready,
        "needs_email": needs_email,
        "needs_api_key": needs_key,
        "modes": get_branch_modes(),
        "tools": {
            "uv": shutil.which("uv") is not None,
            "uvx": shutil.which("uvx") is not None,
            "git": shutil.which("git") is not None,
            "npx": shutil.which("npx") is not None,
        },
        "supp_ai": _supp_ai_status(),
        "shamela": {"mode": "remote_mcp", "endpoint": get_shamela_url()},
        "server_version": __version__,
        "python_version": platform.python_version(),
    }


def deduplicate_papers(papers: Iterable[PaperRecord]) -> list[PaperRecord]:
    """Deduplicate and non-destructively merge papers by DOI, PMID, PMCID, arXiv ID, then title+year."""
    doi_idx: dict[str, int] = {}
    pmid_idx: dict[str, int] = {}
    pmcid_idx: dict[str, int] = {}
    arxiv_idx: dict[str, int] = {}
    title_idx: dict[str, list[int]] = {}
    unique: list[PaperRecord] = []

    def _register(idx: int, rec: PaperRecord, extra_title: str = "") -> None:
        if doi := rec.normalized_doi():
            doi_idx.setdefault(doi, idx)
        if pmid := rec.normalized_pmid():
            pmid_idx.setdefault(pmid, idx)
        if pmcid := rec.normalized_pmcid():
            pmcid_idx.setdefault(pmcid, idx)
        if arxiv_id := rec.normalized_arxiv_id():
            arxiv_idx.setdefault(arxiv_id, idx)
        for tkey in (rec.normalized_title(), extra_title):
            if tkey:
                slots = title_idx.setdefault(tkey, [])
                if idx not in slots:
                    slots.append(idx)

    def _find_match(rec: PaperRecord) -> Optional[int]:
        if (doi := rec.normalized_doi()) and doi in doi_idx:
            return doi_idx[doi]
        if (pmid := rec.normalized_pmid()) and pmid in pmid_idx:
            return pmid_idx[pmid]
        if (pmcid := rec.normalized_pmcid()) and pmcid in pmcid_idx:
            return pmcid_idx[pmcid]
        if (arxiv_id := rec.normalized_arxiv_id()) and arxiv_id in arxiv_idx:
            return arxiv_idx[arxiv_id]
        if (tkey := rec.normalized_title()) and tkey in title_idx:
            for candidate_idx in title_idx[tkey]:
                existing = unique[candidate_idx]
                if existing.year is None or rec.year is None or abs(existing.year - rec.year) <= 1:
                    return candidate_idx
        return None

    for p in papers:
        match_idx = _find_match(p)
        if match_idx is not None:
            merged = unique[match_idx].merge_with(p)
            unique[match_idx] = merged
            _register(match_idx, merged, extra_title=p.normalized_title())
        else:
            cloned = replace(p, authors=list(p.authors), sources=list(p.sources))
            new_idx = len(unique)
            unique.append(cloned)
            _register(new_idx, cloned)
    return unique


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

    phase1_providers = [p for p in selected if not isinstance(p, Phase2Enricher)]
    phase2_enrichers = [p for p in selected if isinstance(p, Phase2Enricher)]

    def _tier_skipped(p: BaseProvider) -> Optional[ProviderSearchResult]:
        if effective_tier == "free" and p.spec.tier != "free":
            return ProviderSearchResult(
                provider_id=p.spec.id,
                status="skipped_missing_key",
                message="Skipped in tier mode 'free' (requires API key / commercial tier).",
            )
        return None

    async def _run_provider(p: BaseProvider, client: httpx.AsyncClient) -> ProviderSearchResult:
        if skipped := _tier_skipped(p):
            return skipped
        return await p.safe_search(query=query, limit=limit_per_provider, client=client)

    async def _run_enricher(
        enricher: Phase2Enricher,
        papers: list[PaperRecord],
        client: httpx.AsyncClient,
    ) -> ProviderSearchResult:
        if skipped := _tier_skipped(enricher):
            return skipped
        return await enricher.enrich_papers(papers, client)

    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        results = list(await asyncio.gather(*[_run_provider(p, client) for p in phase1_providers]))
        all_papers = [paper for res in results for paper in res.papers]
        unique_papers = deduplicate_papers(all_papers)

        if phase2_enrichers:
            if phase1_providers:
                phase2_results = await asyncio.gather(
                    *[_run_enricher(enricher, unique_papers, client) for enricher in phase2_enrichers]
                )
                results.extend(phase2_results)
            else:
                direct_results = await asyncio.gather(
                    *[_run_provider(enricher, client) for enricher in phase2_enrichers]
                )
                results.extend(direct_results)
                direct_papers = [paper for res in direct_results for paper in res.papers]
                unique_papers = deduplicate_papers([*unique_papers, *direct_papers])

    return unique_papers, results
