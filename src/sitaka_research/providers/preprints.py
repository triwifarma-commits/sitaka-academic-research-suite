"""Preprint server providers (arXiv, bioRxiv / medRxiv)."""

from __future__ import annotations

import asyncio
import datetime
import re
import time
import xml.etree.ElementTree as ET
from typing import Optional

import httpx

from ..models import PaperRecord, ProviderSpec, normalize_arxiv_id
from .base import BaseProvider
from .http import (
    TRANSIENT_HTTP_ERRORS,
    LoopBoundLock,
    build_user_agent,
    parse_retry_after,
)
from .parsing import safe_year

_ARXIV_PREFIX_RE = re.compile(r"(?:^|[\s(])(?:all|ti|au|abs|cat|co|jr|rn|id):", re.IGNORECASE)
_ARXIV_BOOL_RE = re.compile(r"\s(?:AND|OR|ANDNOT)\s")
_ARXIV_USER_AGENT = build_user_agent(
    extra="https://github.com/triwifarma-commits/sitaka-academic-research-suite"
)


def _format_arxiv_query(query: str) -> str:
    cleaned = query.strip()
    if _ARXIV_PREFIX_RE.search(cleaned) or _ARXIV_BOOL_RE.search(cleaned):
        return cleaned
    return f"all:{cleaned}"


def parse_arxiv_feed(xml_text: str, provider_id: str = "arxiv") -> list[PaperRecord]:
    """Parse an arXiv Atom XML feed into normalized PaperRecord objects."""
    ns = {
        "atom": "http://www.w3.org/2005/Atom",
        "arxiv": "http://arxiv.org/schemas/atom",
    }
    root = ET.fromstring(xml_text)
    papers: list[PaperRecord] = []
    for entry in root.findall("atom:entry", ns):
        title = (entry.findtext("atom:title", default="", namespaces=ns) or "").strip()
        summary = (entry.findtext("atom:summary", default="", namespaces=ns) or "").strip()
        published = entry.findtext("atom:published", default="", namespaces=ns)
        url = (entry.findtext("atom:id", default="", namespaces=ns) or "").strip()
        if not title and not url:
            continue
        authors = [
            (a.findtext("atom:name", default="", namespaces=ns) or "").strip()
            for a in entry.findall("atom:author", ns)
        ]
        doi = (entry.findtext("arxiv:doi", default="", namespaces=ns) or "").strip() or None
        journal_ref = (entry.findtext("arxiv:journal_ref", default="", namespaces=ns) or "").strip()
        pdf_url: str | None = None
        for link in entry.findall("atom:link", ns):
            if link.attrib.get("title") == "pdf" or link.attrib.get("type") == "application/pdf":
                pdf_url = (link.attrib.get("href") or "").strip() or None
                if pdf_url:
                    break
        if not pdf_url and "/abs/" in url:
            pdf_url = url.replace("/abs/", "/pdf/") + ".pdf"
        papers.append(
            PaperRecord(
                title=" ".join(title.split()),
                provider=provider_id,
                authors=[a for a in authors if a],
                year=safe_year(published),
                doi=doi,
                venue=journal_ref or "arXiv",
                abstract=" ".join(summary.split()),
                url=url or None,
                pdf_url=pdf_url,
                open_access=True,
                arxiv_id=normalize_arxiv_id(url, strip_version=False),
                publication_type="preprint",
            )
        )
    return papers


class ArxivProvider(BaseProvider):
    delay_seconds: float = 3.0
    max_retries: int = 2
    retry_max_wait: float = 10.0
    retry_statuses: tuple[int, ...] = (429, 503)

    def __init__(self, spec: ProviderSpec, timeout: Optional[float] = None) -> None:
        super().__init__(spec, timeout=timeout)
        self._last_request_at: float = 0.0
        self._rate_lock = LoopBoundLock()

    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        params = {"search_query": _format_arxiv_query(query), "start": 0, "max_results": limit}
        headers = {"User-Agent": _ARXIV_USER_AGENT}

        resp: httpx.Response | None = None
        attempts = max(0, int(self.max_retries))
        for attempt in range(attempts + 1):
            transient_exc: BaseException | None = None
            async with self._rate_lock:
                if self._last_request_at > 0 and self.delay_seconds > 0:
                    elapsed = time.monotonic() - self._last_request_at
                    if elapsed < self.delay_seconds:
                        await asyncio.sleep(self.delay_seconds - elapsed)
                self._last_request_at = time.monotonic()
                try:
                    resp = await client.get(
                        self.spec.base_url,
                        params=params,
                        headers=headers,
                        timeout=self.timeout,
                    )
                except TRANSIENT_HTTP_ERRORS as exc:
                    transient_exc = exc

            if transient_exc is not None:
                if attempt >= attempts:
                    raise transient_exc
                if self.delay_seconds > 0:
                    await asyncio.sleep(min(self.delay_seconds, self.retry_max_wait))
                continue

            if resp.status_code in self.retry_statuses and attempt < attempts:
                retry_after = parse_retry_after(resp.headers.get("Retry-After"))
                wait_s = (
                    max(retry_after, self.delay_seconds)
                    if retry_after is not None
                    else self.delay_seconds
                )
                if wait_s > 0:
                    await asyncio.sleep(min(wait_s, self.retry_max_wait))
                continue

            resp.raise_for_status()
            break

        assert resp is not None
        return parse_arxiv_feed(resp.text, provider_id=self.spec.id)


_QUOTED_PHRASE_RE = re.compile(r'"([^"]+)"')


def _biorxiv_matches(query: str, title: str, abstract: str) -> bool:
    hay = f"{title} {abstract}".lower()
    phrases = [p.strip().lower() for p in _QUOTED_PHRASE_RE.findall(query) if p.strip()]
    rem = _QUOTED_PHRASE_RE.sub(" ", query)
    tokens = [t.strip().lower() for t in rem.split() if t.strip()]
    return all(p in hay for p in phrases) and all(t in hay for t in tokens)


class BioRxivProvider(BaseProvider):
    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        # CSHL API filters by date interval (30 records/page) without keyword search.
        end_date = datetime.date.today()
        start_date = end_date - datetime.timedelta(days=365)
        base_root = self.spec.base_url.rstrip("/")
        if base_root.endswith("/biorxiv") or base_root.endswith("/medrxiv"):
            base_root = base_root.rsplit("/", 1)[0]

        papers: list[PaperRecord] = []
        seen_dois: set[str] = set()
        for server, default_venue in (("biorxiv", "bioRxiv"), ("medrxiv", "medRxiv")):
            for page in range(3):
                if len(papers) >= limit:
                    return papers
                cursor = page * 30
                resp = await self._get(
                    client,
                    f"{base_root}/{server}/{start_date.isoformat()}/{end_date.isoformat()}/{cursor}",
                )
                collection = resp.json().get("collection") or []
                if not isinstance(collection, list) or not collection:
                    break
                for item in collection:
                    if not isinstance(item, dict):
                        continue
                    title = str(item.get("title") or "").strip()
                    abstract = str(item.get("abstract") or "").strip()
                    if not _biorxiv_matches(query, title, abstract):
                        continue
                    doi = str(item.get("doi") or "").strip() or None
                    doi_key = doi.lower() if doi else None
                    if doi_key and doi_key in seen_dois:
                        continue
                    if doi_key:
                        seen_dois.add(doi_key)
                    srv = str(item.get("server") or server).strip().lower()
                    host = "medrxiv" if srv == "medrxiv" else "biorxiv"
                    venue = "medRxiv" if host == "medrxiv" else default_venue
                    version = str(item.get("version") or "").strip()
                    ver_suffix = f"v{version}" if version else ""
                    url = (
                        f"https://www.{host}.org/content/{doi}{ver_suffix}"
                        if (doi and ver_suffix)
                        else (f"https://doi.org/{doi}" if doi else None)
                    )
                    pdf_url = (
                        f"https://www.{host}.org/content/{doi}{ver_suffix}.full.pdf"
                        if (doi and ver_suffix)
                        else None
                    )
                    authors = [a.strip() for a in str(item.get("authors") or "").split(";") if a.strip()]
                    papers.append(
                        PaperRecord(
                            title=title,
                            provider=self.spec.id,
                            authors=authors,
                            year=safe_year(item.get("date")),
                            doi=doi,
                            venue=venue,
                            abstract=abstract or None,
                            url=url,
                            pdf_url=pdf_url,
                            open_access=True,
                        )
                    )
                    if len(papers) >= limit:
                        return papers
                if len(collection) < 30:
                    break
        return papers
