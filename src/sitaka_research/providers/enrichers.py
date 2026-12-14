"""Phase-2 DOI enrichers (Unpaywall OA PDF & OpenCitations citation count)."""

from __future__ import annotations

import asyncio
import re
import time
from typing import Any
from urllib.parse import quote

import httpx

from ..config import get_env
from ..models import PaperRecord, ProviderSearchResult, normalize_doi
from .base import Phase2Enricher
from .parsing import safe_count, safe_year


def pick_oa_pdf(data: dict[str, Any]) -> tuple[str | None, bool]:
    """Select the best Open-Access PDF or landing URL from an Unpaywall payload."""
    best_oa = data.get("best_oa_location") or {}
    best_pdf = best_oa.get("url_for_pdf") if isinstance(best_oa, dict) else None
    best_url = best_oa.get("url") if isinstance(best_oa, dict) else None
    if best_pdf:
        return str(best_pdf), True
    fallback_url = str(best_url) if best_url else None
    for loc in data.get("oa_locations") or []:
        if isinstance(loc, dict):
            if loc.get("url_for_pdf"):
                return str(loc["url_for_pdf"]), True
            if not fallback_url and loc.get("url"):
                fallback_url = str(loc["url"])
    return fallback_url, bool(data.get("is_oa")) or bool(fallback_url)


def parse_unpaywall_record(
    data: dict[str, Any],
    fallback_doi: str,
    *,
    provider_id: str = "unpaywall",
    fallback_title_to_doi: bool = False,
) -> PaperRecord:
    """Normalize an Unpaywall /v2/<doi> JSON payload into a PaperRecord."""
    authors = [
        f"{a.get('given', '')} {a.get('family', '')}".strip()
        for a in (data.get("z_authors") or [])
        if isinstance(a, dict)
    ]
    pdf_url, is_oa = pick_oa_pdf(data)
    raw_title = data.get("title")
    title = str(raw_title or (data.get("doi") or fallback_doi if fallback_title_to_doi else ""))
    return PaperRecord(
        title=title,
        provider=provider_id,
        authors=[a for a in authors if a],
        year=safe_year(data.get("year")),
        doi=data.get("doi") or fallback_doi,
        venue=data.get("journal_name"),
        url=data.get("doi_url") or f"https://doi.org/{fallback_doi}",
        pdf_url=pdf_url,
        open_access=is_oa,
        publisher=data.get("publisher"),
        publication_type=data.get("genre"),
    )


class UnpaywallProvider(Phase2Enricher):
    """DOI-to-Open-Access PDF enricher (/v2/<doi>; /v2/search was retired 410 Gone)."""

    def is_configured(self) -> bool:
        return bool(self.primary_key())

    async def fetch_doi_payload(self, doi: str, client: httpx.AsyncClient) -> dict[str, Any] | None:
        email = get_env("UNPAYWALL_EMAIL")
        if not email or not doi:
            return None
        clean_doi = quote(doi.strip(), safe="/")
        resp = await self._get(
            client,
            f"{self.spec.base_url}/{clean_doi}",
            params={"email": email},
            allow_statuses=(404,),
        )
        if resp.status_code == 404:
            return None
        data = resp.json()
        return data if isinstance(data, dict) else None

    _fetch_doi = fetch_doi_payload

    async def fetch_doi_record(
        self,
        doi: str,
        client: httpx.AsyncClient,
        *,
        fallback_title_to_doi: bool = False,
    ) -> PaperRecord | None:
        data = await self.fetch_doi_payload(doi, client)
        if not data:
            return None
        return parse_unpaywall_record(
            data,
            doi,
            provider_id=self.spec.id,
            fallback_title_to_doi=fallback_title_to_doi,
        )

    async def resolve_doi(self, doi: str, client: httpx.AsyncClient) -> str | None:
        data = await self.fetch_doi_payload(doi, client)
        if not data:
            return None
        pdf_url, _ = pick_oa_pdf(data)
        return pdf_url

    async def enrich_papers(
        self,
        papers: list[PaperRecord],
        client: httpx.AsyncClient,
    ) -> ProviderSearchResult:
        if not self.is_configured():
            return ProviderSearchResult(
                provider_id=self.spec.id,
                status="skipped_missing_key",
                message=self.missing_key_hint(),
            )
        start = time.perf_counter()
        targets = [p for p in papers if p.normalized_doi() and not p.pdf_url][
            : self.max_enrichment_targets
        ]
        if not targets:
            return ProviderSearchResult(
                provider_id=self.spec.id,
                status="ok",
                message="DOI->PDF enricher (no DOIs missing PDF to enrich).",
                elapsed_ms=round((time.perf_counter() - start) * 1000.0, 1),
            )

        semaphore = asyncio.Semaphore(max(1, self.enrichment_concurrency))

        async def _resolve_one(paper: PaperRecord) -> str | None:
            async with semaphore:
                return await self.resolve_doi(paper.normalized_doi() or "", client)

        resolved = await asyncio.gather(
            *[_resolve_one(p) for p in targets],
            return_exceptions=True,
        )
        enriched = 0
        for paper, pdf_or_err in zip(targets, resolved):
            if isinstance(pdf_or_err, str) and pdf_or_err:
                paper.pdf_url = pdf_or_err
                paper.open_access = True
                paper.add_source(self.spec.id)
                enriched += 1
        return ProviderSearchResult(
            provider_id=self.spec.id,
            status="ok",
            message=f"DOI->PDF enricher (resolved {enriched}/{len(targets)} OA PDFs).",
            elapsed_ms=round((time.perf_counter() - start) * 1000.0, 1),
        )

    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        # Unpaywall /v2/search returns 410 Gone; support direct DOI lookup and otherwise rely on Phase-2 enrichment.
        doi = normalize_doi(query)
        if not doi:
            return []
        record = await self.fetch_doi_record(doi, client, fallback_title_to_doi=True)
        return [record] if record is not None else []


_OC_BRACKET_ID_RE = re.compile(r"\s*\[[^\]]*\]")


def _clean_oc_text(raw: Any) -> str:
    """Strip OpenCitations inline bracketed identifiers (e.g. [omid:...], [issn:...])."""
    if not isinstance(raw, str):
        return ""
    return _OC_BRACKET_ID_RE.sub("", raw).strip()


class OpenCitationsProvider(Phase2Enricher):
    """Phase-2 DOI-to-citation enricher (Index v2) & direct DOI lookup (Meta v1)."""

    max_retries: int = 1
    retry_delay: float = 1.5
    retry_max_wait: float = 3.0
    retry_statuses: tuple[int, ...] = (429, 503)

    def _headers(self) -> dict[str, str]:
        token = get_env("OPENCITATIONS_ACCESS_TOKEN")
        return {"authorization": token} if token else {}

    async def resolve_citations(self, doi: str, client: httpx.AsyncClient) -> int | None:
        normalized = normalize_doi(doi) if doi else None
        if not normalized:
            return None
        clean_doi = quote(normalized, safe="/")
        url = f"{self.spec.base_url}/doi:{clean_doi}"
        resp = await self._get(
            client,
            url,
            headers=self._headers(),
            allow_statuses=(404,),
        )
        if resp.status_code == 404:
            return None
        payload = resp.json()
        if isinstance(payload, list) and payload and isinstance(payload[0], dict):
            return safe_count(payload[0].get("count"))
        return None

    async def fetch_meta(self, doi: str, client: httpx.AsyncClient) -> dict[str, Any] | None:
        clean_doi = quote(doi, safe="/")
        url = f"https://api.opencitations.net/meta/v1/metadata/doi:{clean_doi}"
        resp = await self._get(
            client,
            url,
            headers=self._headers(),
            allow_statuses=(404,),
        )
        if resp.status_code == 404:
            return None
        payload = resp.json()
        if isinstance(payload, list) and payload and isinstance(payload[0], dict):
            return payload[0]
        return None

    _fetch_meta = fetch_meta

    async def enrich_papers(
        self,
        papers: list[PaperRecord],
        client: httpx.AsyncClient,
    ) -> ProviderSearchResult:
        start = time.perf_counter()
        targets = [p for p in papers if p.normalized_doi() and p.citations is None][
            : self.max_enrichment_targets
        ]
        if not targets:
            return ProviderSearchResult(
                provider_id=self.spec.id,
                status="ok",
                message="DOI->Citation enricher (no DOIs missing citation count).",
                elapsed_ms=round((time.perf_counter() - start) * 1000.0, 1),
            )

        semaphore = asyncio.Semaphore(max(1, self.enrichment_concurrency))

        async def _resolve_one(paper: PaperRecord) -> int | None:
            async with semaphore:
                return await self.resolve_citations(paper.normalized_doi() or "", client)

        resolved = await asyncio.gather(
            *[_resolve_one(p) for p in targets],
            return_exceptions=True,
        )
        enriched = 0
        for paper, count_or_err in zip(targets, resolved):
            if isinstance(count_or_err, int):
                paper.citations = count_or_err
                paper.add_source(self.spec.id)
                enriched += 1
        return ProviderSearchResult(
            provider_id=self.spec.id,
            status="ok",
            message=f"DOI->Citation enricher (resolved {enriched}/{len(targets)} counts).",
            elapsed_ms=round((time.perf_counter() - start) * 1000.0, 1),
        )

    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        doi = normalize_doi(query)
        if not doi:
            return []
        meta, citations = await asyncio.gather(
            self.fetch_meta(doi, client),
            self.resolve_citations(doi, client),
        )
        if meta is None and citations is None:
            return []
        meta = meta or {}
        raw_authors = str(meta.get("author") or "")
        authors = [_clean_oc_text(part) for part in raw_authors.split(";") if _clean_oc_text(part)]
        venue = _clean_oc_text(meta.get("venue")) or _clean_oc_text(meta.get("publisher")) or None
        title = str(meta.get("title") or "").strip() or doi
        return [
            PaperRecord(
                title=title,
                provider=self.spec.id,
                authors=authors,
                year=safe_year(meta.get("pub_date")),
                doi=doi,
                venue=venue,
                url=f"https://doi.org/{doi}",
                citations=citations,
                open_access=False,
            )
        ]
