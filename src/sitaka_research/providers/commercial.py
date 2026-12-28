"""API-key, hybrid, and commercial academic providers (S2, CORE, NASA ADS, Scopus, Springer, IEEE, Scholar, WoS)."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

import httpx

from ..config import get_env, get_mode, resolve_nasa_ads_base_url
from ..models import PaperRecord
from .base import BaseProvider
from .parsing import as_list, clamp_limit, safe_count, safe_year


def _extract_springer_abstract(raw: Any) -> str | None:
    """Extract plain text abstract from Springer Meta (str) or OpenAccess (dict/list) payloads."""
    if raw is None:
        return None
    if isinstance(raw, str):
        text = " ".join(raw.split())
        return text or None
    if isinstance(raw, list):
        parts = [_extract_springer_abstract(item) for item in raw]
        joined = " ".join(p for p in parts if p)
        return joined or None
    if isinstance(raw, dict):
        if "p" in raw:
            p_text = _extract_springer_abstract(raw["p"])
            h1 = raw.get("h1")
            if isinstance(h1, str) and h1.strip().lower() not in ("", "abstract"):
                return f"{h1.strip()}: {p_text}" if p_text else h1.strip()
            if p_text:
                return p_text
        parts = []
        for k, v in raw.items():
            if k == "h1" and isinstance(v, str) and v.strip().lower() == "abstract":
                continue
            extracted = _extract_springer_abstract(v)
            if extracted:
                parts.append(extracted)
        joined = " ".join(parts)
        return joined or None
    return str(raw).strip() or None


def _extract_springer_urls(raw_urls: Any, doi: str | None) -> tuple[str | None, str | None]:
    """Extract preferred landing URL (html/first) and direct PDF URL from Springer url list."""
    html_url: str | None = None
    first_url: str | None = None
    pdf_url: str | None = None

    for item in as_list(raw_urls):
        if isinstance(item, str):
            val = item.strip()
            if not val:
                continue
            if first_url is None:
                first_url = val
            if pdf_url is None and val.lower().endswith(".pdf"):
                pdf_url = val
            continue
        if not isinstance(item, dict):
            continue
        val = str(item.get("value") or "").strip()
        if not val:
            continue
        fmt = str(item.get("format") or "").strip().lower()
        if first_url is None:
            first_url = val
        if fmt == "pdf" or (not fmt and val.lower().endswith(".pdf")):
            if pdf_url is None:
                pdf_url = val
        elif fmt == "html" and html_url is None:
            html_url = val

    landing_url = html_url or first_url or (f"https://doi.org/{doi}" if doi else None)
    return landing_url, pdf_url


class SemanticScholarProvider(BaseProvider):
    max_retries: int = 2
    retry_delay: float = 1.5
    retry_max_wait: float = 6.0
    retry_statuses: tuple[int, ...] = (429,)

    def status(self) -> str:
        if get_mode("SEMANTIC_SCHOLAR_MODE") == "key":
            return "READY" if self.primary_key() else "NEEDS_API_KEY"
        return super().status()

    def is_configured(self) -> bool:
        if get_mode("SEMANTIC_SCHOLAR_MODE") == "key":
            return bool(self.primary_key())
        return super().is_configured()

    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        headers: dict[str, str] = {}
        mode = get_mode("SEMANTIC_SCHOLAR_MODE")
        if mode in ("auto", "key"):
            if api_key := self.primary_key():
                headers["x-api-key"] = api_key
        uses_bulk_ops = any(op in query for op in ("|", "+", "*", "~"))
        endpoint = f"{self.spec.base_url}/bulk" if uses_bulk_ops else self.spec.base_url
        params: dict[str, Any] = {
            "query": query,
            "fields": (
                "title,authors,year,venue,abstract,externalIds,url,openAccessPdf,"
                "isOpenAccess,citationCount,journal,publicationTypes"
            ),
        }
        if not uses_bulk_ops:
            params["limit"] = clamp_limit(limit, 100)

        resp = await self._get(client, endpoint, params=params, headers=headers)
        papers: list[PaperRecord] = []
        for item in resp.json().get("data") or []:
            if not isinstance(item, dict):
                continue
            ext = item.get("externalIds") or {}
            oa = item.get("openAccessPdf") or {}
            journal = item.get("journal") if isinstance(item.get("journal"), dict) else {}
            pub_types = item.get("publicationTypes") if isinstance(item.get("publicationTypes"), list) else []
            pdf_url = oa.get("url") if isinstance(oa, dict) else None
            if not pdf_url and isinstance(ext, dict) and ext.get("ArXiv"):
                pdf_url = f"https://arxiv.org/pdf/{str(ext['ArXiv']).strip()}.pdf"
            is_oa = bool(pdf_url) or bool(item.get("isOpenAccess"))
            papers.append(
                PaperRecord(
                    title=item.get("title") or "",
                    provider=self.spec.id,
                    authors=[
                        a.get("name", "")
                        for a in (item.get("authors") or [])
                        if isinstance(a, dict) and a.get("name")
                    ],
                    year=safe_year(item.get("year")),
                    doi=ext.get("DOI") if isinstance(ext, dict) else None,
                    venue=item.get("venue") or journal.get("name"),
                    abstract=item.get("abstract"),
                    url=item.get("url"),
                    pdf_url=pdf_url,
                    citations=item.get("citationCount"),
                    open_access=is_oa,
                    pmid=ext.get("PubMed") if isinstance(ext, dict) else None,
                    pmcid=ext.get("PubMedCentral") if isinstance(ext, dict) else None,
                    arxiv_id=ext.get("ArXiv") if isinstance(ext, dict) else None,
                    volume=journal.get("volume"),
                    pages=journal.get("pages"),
                    publication_type=str(pub_types[0]) if pub_types else None,
                )
            )
        return papers


class COREProvider(BaseProvider):
    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        headers: dict[str, str] = {}
        if api_key := self.primary_key():
            headers["Authorization"] = f"Bearer {api_key}"
        endpoint_mode = get_mode("CORE_API_ENDPOINT")
        endpoint = (
            "https://api.core.ac.uk/v3/search/outputs/"
            if endpoint_mode == "outputs"
            else self.spec.base_url
        )
        resp = await self._get(
            client,
            endpoint,
            params={"q": query, "limit": clamp_limit(limit, 100)},
            headers=headers,
        )
        papers: list[PaperRecord] = []
        for item in resp.json().get("results") or []:
            if not isinstance(item, dict):
                continue
            authors = [
                a.get("name", "")
                for a in (item.get("authors") or [])
                if isinstance(a, dict) and a.get("name")
            ]
            link_map = {
                str(link.get("type") or "").lower(): str(link.get("url") or "").strip()
                for link in (item.get("links") or [])
                if isinstance(link, dict) and link.get("url")
            }
            fulltext_urls = [
                str(u).strip() for u in (item.get("sourceFulltextUrls") or []) if str(u or "").strip()
            ]
            download_url = str(item.get("downloadUrl") or "").strip() or None
            pdf_url = download_url or link_map.get("download") or (fulltext_urls[0] if fulltext_urls else None)
            record_url = link_map.get("display") or link_map.get("reader") or pdf_url
            journals = item.get("journals") or []
            journal_title = (
                journals[0].get("title")
                if isinstance(journals, list) and journals and isinstance(journals[0], dict)
                else None
            )
            venue = str(journal_title or item.get("publisher") or "").strip() or None
            doi = str(item.get("doi") or "").strip() or None
            papers.append(
                PaperRecord(
                    title=item.get("title") or "",
                    provider=self.spec.id,
                    authors=authors,
                    year=safe_year(item.get("yearPublished")),
                    doi=doi,
                    venue=venue,
                    abstract=item.get("abstract"),
                    url=record_url,
                    pdf_url=pdf_url,
                    citations=safe_count(item.get("citationCount")),
                    open_access=bool(pdf_url) or (item.get("fulltextStatus") == "enabled"),
                )
            )
        return papers


class NASAADSProvider(BaseProvider):
    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        base_url = resolve_nasa_ads_base_url(
            get_env("NASA_ADS_BASE_URL", self.spec.base_url),
            default=self.spec.base_url,
        )
        headers = {"Authorization": f"Bearer {self.primary_key()}"}
        resp = await self._get(
            client,
            base_url,
            params={
                "q": query,
                "rows": clamp_limit(limit, 2000),
                "fl": "title,author,year,doi,pub,abstract,citation_count,bibcode,esources,property",
            },
            headers=headers,
        )
        papers: list[PaperRecord] = []
        docs = (resp.json().get("response") or {}).get("docs") or []
        web_host = (
            "https://ui.adsabs.harvard.edu"
            if f".{urlparse(base_url).hostname}".endswith(".adsabs.harvard.edu")
            else "https://scixplorer.org"
        )
        for doc in docs:
            if not isinstance(doc, dict):
                continue
            titles = doc.get("title") or []
            dois = doc.get("doi") or []
            bibcode = str(doc.get("bibcode") or "").strip() or None
            esources = {str(e).upper() for e in (doc.get("esources") or []) if e}
            props = [str(p).upper() for p in (doc.get("property") or []) if p]
            pdf_source = next(
                (src for src in ("EPRINT_PDF", "ADS_PDF", "PUB_PDF") if src in esources), None
            )
            pdf_url = f"{web_host}/link_gateway/{bibcode}/{pdf_source}" if (bibcode and pdf_source) else None
            raw_abs = doc.get("abstract")
            abstract = (
                raw_abs[0]
                if isinstance(raw_abs, list) and raw_abs
                else (raw_abs if isinstance(raw_abs, str) else None)
            )
            papers.append(
                PaperRecord(
                    title=(
                        titles[0]
                        if isinstance(titles, list) and titles
                        else (titles if isinstance(titles, str) else "")
                    ),
                    provider=self.spec.id,
                    authors=doc.get("author") or [],
                    year=safe_year(doc.get("year")),
                    doi=(
                        dois[0]
                        if isinstance(dois, list) and dois
                        else (dois if isinstance(dois, str) else None)
                    ),
                    venue=doc.get("pub"),
                    abstract=abstract,
                    url=f"{web_host}/abs/{bibcode}/abstract" if bibcode else None,
                    pdf_url=pdf_url,
                    citations=safe_count(doc.get("citation_count")),
                    open_access=bool(pdf_url) or any("OPENACCESS" in p for p in props),
                )
            )
        return papers


_SCOPUS_FIELD_RE = re.compile(
    r"\b(?:TITLE|ABS|KEY|TITLE-ABS-KEY|AUTH|AUTHOR-NAME|DOI|ISSN|EISSN|SRCTITLE|PUBYEAR|EID|PMID)\s*\(",
    re.IGNORECASE,
)


def _format_scopus_query(query: str) -> str:
    cleaned = query.strip()
    return cleaned if _SCOPUS_FIELD_RE.search(cleaned) else f"TITLE-ABS-KEY({cleaned})"


class ScopusProvider(BaseProvider):
    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        headers = {"X-ELS-APIKey": self.primary_key(), "Accept": "application/json"}
        params: dict[str, Any] = {
            "query": _format_scopus_query(query),
            "count": clamp_limit(limit, 25),
        }
        if insttoken := get_env("SCOPUS_INSTTOKEN"):
            headers["X-ELS-Insttoken"] = insttoken
            params["view"] = "COMPLETE"
        resp = await self._get(client, self.spec.base_url, params=params, headers=headers)
        entries = (resp.json().get("search-results") or {}).get("entry") or []
        papers: list[PaperRecord] = []
        for e in entries:
            if not isinstance(e, dict) or e.get("error"):
                continue
            raw_authors = e.get("author")
            if isinstance(raw_authors, list) and raw_authors:
                authors = [
                    str(a.get("authname") or "").strip()
                    for a in raw_authors
                    if isinstance(a, dict) and a.get("authname")
                ]
            else:
                creator = e.get("dc:creator")
                authors = [creator] if creator else []
            doi = str(e.get("prism:doi") or "").strip() or None
            scopus_link = next(
                (
                    str(link.get("@href") or "").strip()
                    for link in (e.get("link") or [])
                    if isinstance(link, dict) and link.get("@ref") == "scopus" and link.get("@href")
                ),
                None,
            )
            url = scopus_link or (f"https://doi.org/{doi}" if doi else e.get("prism:url"))
            is_oa = (e.get("openaccessFlag") is True) or (str(e.get("openaccess") or "").strip() == "1")
            papers.append(
                PaperRecord(
                    title=e.get("dc:title") or "",
                    provider=self.spec.id,
                    authors=authors,
                    year=safe_year(e.get("prism:coverDate")),
                    doi=doi,
                    venue=e.get("prism:publicationName"),
                    abstract=e.get("dc:description"),
                    url=url,
                    citations=safe_count(e.get("citedby-count")),
                    open_access=is_oa,
                )
            )
        return papers


class SpringerNatureProvider(BaseProvider):
    max_retries: int = 1
    retry_delay: float = 1.5
    retry_max_wait: float = 3.0
    retry_statuses: tuple[int, ...] = (429,)

    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        api_mode = get_mode("SPRINGER_API_MODE")
        endpoint = (
            "https://api.springernature.com/openaccess/json"
            if api_mode == "openaccess"
            else self.spec.base_url
        )
        params = {
            "q": query,
            "p": clamp_limit(limit, 100),
            "api_key": self.primary_key(),
        }
        resp = await self._get(client, endpoint, params=params)
        papers: list[PaperRecord] = []
        for rec in resp.json().get("records") or []:
            if not isinstance(rec, dict):
                continue
            authors = [
                c.get("creator", "")
                for c in (rec.get("creators") or [])
                if isinstance(c, dict) and c.get("creator")
            ]
            doi = rec.get("doi")
            landing_url, pdf_url = _extract_springer_urls(rec.get("url"), doi)
            oa_flag = rec.get("openaccess") if "openaccess" in rec else rec.get("openAccess")
            is_oa = (
                (oa_flag is True)
                or (str(oa_flag or "").strip().lower() == "true")
                or (api_mode == "openaccess")
                or bool(pdf_url)
            )
            papers.append(
                PaperRecord(
                    title=rec.get("title") or "",
                    provider=self.spec.id,
                    authors=authors,
                    year=safe_year(rec.get("publicationDate")),
                    doi=doi,
                    venue=rec.get("publicationName"),
                    abstract=_extract_springer_abstract(rec.get("abstract")),
                    url=landing_url,
                    pdf_url=pdf_url,
                    open_access=is_oa,
                )
            )
        return papers


class IEEEXploreProvider(BaseProvider):
    max_retries: int = 1
    retry_delay: float = 1.5
    retry_max_wait: float = 3.0
    retry_statuses: tuple[int, ...] = (429,)

    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        resp = await self._get(
            client,
            self.spec.base_url,
            params={
                "querytext": query,
                "max_records": clamp_limit(limit, 200),
                "apikey": self.primary_key(),
            },
        )
        papers: list[PaperRecord] = []
        for art in resp.json().get("articles") or []:
            if not isinstance(art, dict):
                continue
            authors_obj = art.get("authors")
            raw_authors = authors_obj.get("authors", []) if isinstance(authors_obj, dict) else []
            authors = [
                str(a.get("full_name", "")).strip()
                for a in as_list(raw_authors)
                if isinstance(a, dict) and a.get("full_name")
            ]
            doi = art.get("doi")
            article_number = str(art.get("article_number") or "").strip()
            landing_url = (
                art.get("html_url")
                or (
                    f"https://ieeexplore.ieee.org/document/{article_number}"
                    if article_number
                    else None
                )
                or (f"https://doi.org/{doi}" if doi else None)
            )
            access_type = str(art.get("access_type") or art.get("accessType") or "").strip().lower()
            is_oa = access_type in ("open access", "ephemera")
            papers.append(
                PaperRecord(
                    title=art.get("title") or "",
                    provider=self.spec.id,
                    authors=authors,
                    year=safe_year(art.get("publication_year")),
                    doi=doi,
                    venue=art.get("publication_title"),
                    abstract=art.get("abstract"),
                    url=landing_url,
                    pdf_url=art.get("pdf_url"),
                    citations=safe_count(art.get("citing_paper_count")),
                    open_access=is_oa,
                )
            )
        return papers


_SCHOLAR_YEAR_RE = re.compile(r"\b(19\d{2}|20\d{2})\b")


def _extract_scholar_pdf(resources: Any) -> str | None:
    """Extract first PDF link from SerpAPI Google Scholar resources array."""
    for res in as_list(resources):
        if not isinstance(res, dict):
            continue
        link = str(res.get("link") or "").strip()
        if not link:
            continue
        fmt = str(res.get("file_format") or "").strip().lower()
        if fmt == "pdf" or link.lower().split("?", 1)[0].endswith(".pdf"):
            return link
    return None


class GoogleScholarSerpAPIProvider(BaseProvider):
    max_retries: int = 1
    retry_delay: float = 1.5
    retry_max_wait: float = 3.0
    retry_statuses: tuple[int, ...] = (429,)

    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        resp = await self._get(
            client,
            self.spec.base_url,
            params={
                "engine": "google_scholar",
                "q": query,
                "num": clamp_limit(limit, 20),
                "api_key": self.primary_key(),
            },
        )
        papers: list[PaperRecord] = []
        for item in resp.json().get("organic_results") or []:
            if not isinstance(item, dict):
                continue
            pub_info = item.get("publication_info")
            pub_dict = pub_info if isinstance(pub_info, dict) else {}
            authors = [
                str(a.get("name", "")).strip()
                for a in as_list(pub_dict.get("authors"))
                if isinstance(a, dict) and a.get("name")
            ]
            summary = pub_dict.get("summary")
            year_match = _SCHOLAR_YEAR_RE.search(summary) if isinstance(summary, str) else None
            year = int(year_match.group(1)) if year_match else None
            inline_links = item.get("inline_links")
            cited_by = inline_links.get("cited_by") if isinstance(inline_links, dict) else None
            cited = cited_by.get("total") if isinstance(cited_by, dict) else None
            pdf_url = _extract_scholar_pdf(item.get("resources"))
            papers.append(
                PaperRecord(
                    title=item.get("title") or "",
                    provider=self.spec.id,
                    authors=authors,
                    year=year,
                    venue=summary if isinstance(summary, str) else None,
                    abstract=item.get("snippet"),
                    url=item.get("link") or pdf_url,
                    pdf_url=pdf_url,
                    citations=safe_count(cited),
                    open_access=bool(pdf_url),
                )
            )
        return papers


_WOS_FIELD_RE = re.compile(r"\b[A-Z]{2,3}=")


def _format_wos_query(query: str) -> str:
    """Wrap plain text query in TS=(...) unless it already uses WoS field tags."""
    cleaned = query.strip()
    if _WOS_FIELD_RE.search(cleaned):
        return cleaned
    return f"TS=({cleaned})"


class WebOfScienceProvider(BaseProvider):
    """Clarivate Web of Science API Expanded (paid) & Starter API (Free Trial / Institutional)."""

    max_retries: int = 1
    retry_delay: float = 1.5
    retry_max_wait: float = 3.0
    retry_statuses: tuple[int, ...] = (429,)

    def _parse_starter_hits(self, data: dict[str, Any]) -> list[PaperRecord]:
        papers: list[PaperRecord] = []
        for hit in as_list(data.get("hits")):
            if not isinstance(hit, dict):
                continue
            uid = hit.get("uid")
            source = hit.get("source") if isinstance(hit.get("source"), dict) else {}
            names = hit.get("names") if isinstance(hit.get("names"), dict) else {}
            authors = [
                str(a.get("displayName") or a.get("wosStandard") or "").strip()
                for a in as_list(names.get("authors"))
                if isinstance(a, dict) and (a.get("displayName") or a.get("wosStandard"))
            ]
            ids = hit.get("identifiers") if isinstance(hit.get("identifiers"), dict) else {}
            links = hit.get("links") if isinstance(hit.get("links"), dict) else {}
            cits = [c for c in as_list(hit.get("citations")) if isinstance(c, dict)]
            citations = safe_count(cits[0].get("count")) if cits else None
            url = links.get("record") or (
                f"https://www.webofscience.com/wos/woscc/full-record/{uid}" if uid else None
            )
            papers.append(
                PaperRecord(
                    title=hit.get("title") or "",
                    provider=self.spec.id,
                    authors=authors,
                    year=safe_year(source.get("publishYear")),
                    doi=ids.get("doi"),
                    venue=source.get("sourceTitle"),
                    url=url,
                    citations=citations,
                )
            )
        return papers

    def _parse_expanded_recs(self, data: dict[str, Any]) -> list[PaperRecord]:
        records_root = ((data.get("Data") or {}).get("Records") or {}).get("records") or {}
        recs = as_list(records_root.get("REC") if isinstance(records_root, dict) else records_root)

        papers: list[PaperRecord] = []
        for rec in recs:
            if not isinstance(rec, dict):
                continue
            uid = rec.get("UID")
            static_summary = (rec.get("static_data") or {}).get("summary") or {}
            titles_list = as_list((static_summary.get("titles") or {}).get("title"))
            title = ""
            venue = None
            for t in titles_list:
                if not isinstance(t, dict):
                    continue
                if t.get("type") == "item" and not title:
                    title = str(t.get("content") or "")
                elif t.get("type") == "source" and not venue:
                    venue = str(t.get("content") or "")
            if not title and titles_list and isinstance(titles_list[0], dict):
                title = str(titles_list[0].get("content") or "")

            names = as_list((static_summary.get("names") or {}).get("name"))
            authors = [
                str(n.get("full_name") or n.get("display_name") or "").strip()
                for n in names
                if isinstance(n, dict) and (n.get("full_name") or n.get("display_name"))
            ]
            pub_info = static_summary.get("pub_info") or {}
            if isinstance(pub_info, list):
                pub_info = pub_info[0] if pub_info and isinstance(pub_info[0], dict) else {}

            dyn = rec.get("dynamic_data") or {}
            ids_list = as_list(
                ((dyn.get("cluster_related") or {}).get("identifiers") or {}).get("identifier")
            )
            doi = next(
                (
                    str(i.get("value"))
                    for i in ids_list
                    if isinstance(i, dict) and i.get("type") in ("doi", "xref_doi") and i.get("value")
                ),
                None,
            )
            tc_list = as_list(((dyn.get("citation_related") or {}).get("tc_list") or {}).get("silo_tc"))
            citations = (
                safe_count(tc_list[0].get("local_count"))
                if tc_list and isinstance(tc_list[0], dict)
                else None
            )

            papers.append(
                PaperRecord(
                    title=title,
                    provider=self.spec.id,
                    authors=authors,
                    year=safe_year(pub_info.get("pubyear")),
                    doi=doi,
                    venue=venue,
                    url=f"https://www.webofscience.com/wos/woscc/full-record/{uid}" if uid else None,
                    citations=citations,
                )
            )
        return papers

    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        headers = {"X-ApiKey": self.primary_key(), "Accept": "application/json"}
        api_mode = get_mode("WOS_API_MODE")
        db_id = get_env("WOS_DATABASE_ID", "WOK" if api_mode == "expanded" else "WOS") or (
            "WOK" if api_mode == "expanded" else "WOS"
        )
        wos_query = _format_wos_query(query)

        if api_mode == "starter":
            resp = await self._get(
                client,
                "https://api.clarivate.com/apis/wos-starter/v1/documents",
                params={
                    "db": db_id,
                    "q": wos_query,
                    "limit": clamp_limit(limit, 50),
                    "page": 1,
                },
                headers=headers,
            )
            return self._parse_starter_hits(resp.json() or {})

        resp = await self._get(
            client,
            self.spec.base_url,
            params={
                "databaseId": db_id,
                "usrQuery": wos_query,
                "count": clamp_limit(limit, 100),
                "firstRecord": 1,
            },
            headers=headers,
        )
        return self._parse_expanded_recs(resp.json() or {})
