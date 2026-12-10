"""Tier 2 & Tier 3: API-Key & Hybrid Academic Providers."""

from __future__ import annotations

from typing import Any

import httpx

from ..config import get_env
from ..models import PaperRecord
from .base import BaseProvider


def _safe_int(val: Any) -> int | None:
    try:
        return int(str(val)[:4]) if val is not None else None
    except (ValueError, TypeError):
        return None


def _safe_count(val: Any) -> int | None:
    """Parse a full integer count without 4-digit year truncation."""
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, int):
        return val
    try:
        cleaned = str(val).replace(",", "").strip()
        return int(cleaned) if cleaned else None
    except (ValueError, TypeError):
        return None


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


class SemanticScholarProvider(BaseProvider):
    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        headers: dict[str, str] = {}
        mode = get_env("SEMANTIC_SCHOLAR_MODE", "auto").lower()
        if mode in ("auto", "key"):
            if api_key := self.primary_key():
                headers["x-api-key"] = api_key
        uses_bulk_ops = any(op in query for op in ("|", "+", "*", "~"))
        endpoint = f"{self.spec.base_url}/bulk" if uses_bulk_ops else self.spec.base_url
        params: dict[str, Any] = {
            "query": query,
            "fields": "title,authors,year,venue,abstract,externalIds,url,openAccessPdf,citationCount",
        }
        if not uses_bulk_ops:
            params["limit"] = limit
        resp = await client.get(endpoint, params=params, headers=headers)
        resp.raise_for_status()
        papers: list[PaperRecord] = []
        for item in resp.json().get("data") or []:
            ext = item.get("externalIds") or {}
            oa = item.get("openAccessPdf") or {}
            papers.append(
                PaperRecord(
                    title=item.get("title") or "",
                    provider=self.spec.id,
                    authors=[a.get("name", "") for a in (item.get("authors") or []) if isinstance(a, dict) and a.get("name")],
                    year=_safe_int(item.get("year")),
                    doi=ext.get("DOI"),
                    venue=item.get("venue"),
                    abstract=item.get("abstract"),
                    url=item.get("url"),
                    pdf_url=oa.get("url"),
                    citations=item.get("citationCount"),
                    open_access=bool(oa.get("url")),
                )
            )
        return papers


class PubMedProvider(BaseProvider):
    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        api_key = get_env("NCBI_API_KEY")
        email = get_env("NCBI_EMAIL")

        esearch_params: dict[str, Any] = {
            "db": "pubmed",
            "term": query,
            "retmax": limit,
            "retmode": "json",
            "tool": "SitakaResearch",
        }
        if api_key:
            esearch_params["api_key"] = api_key
        if email:
            esearch_params["email"] = email

        s_resp = await client.get(f"{self.spec.base_url}/esearch.fcgi", params=esearch_params)
        s_resp.raise_for_status()
        ids = s_resp.json().get("esearchresult", {}).get("idlist", [])
        if not ids:
            return []

        esummary_params: dict[str, Any] = {
            "db": "pubmed",
            "id": ",".join(ids),
            "retmode": "json",
            "tool": "SitakaResearch",
        }
        if api_key:
            esummary_params["api_key"] = api_key
        if email:
            esummary_params["email"] = email

        sum_resp = await client.get(f"{self.spec.base_url}/esummary.fcgi", params=esummary_params)
        sum_resp.raise_for_status()
        result = sum_resp.json().get("result") or {}
        papers: list[PaperRecord] = []
        for pid in ids:
            rec = result.get(pid)
            if not isinstance(rec, dict):
                rec = {}
            authors = [a.get("name", "") for a in (rec.get("authors") or []) if isinstance(a, dict) and a.get("name")]
            doi = next(
                (aid.get("value") for aid in (rec.get("articleids") or []) if isinstance(aid, dict) and aid.get("idtype") == "doi"),
                None,
            )
            papers.append(
                PaperRecord(
                    title=rec.get("title") or "",
                    provider=self.spec.id,
                    authors=authors,
                    year=_safe_int(rec.get("pubdate")),
                    doi=doi,
                    venue=rec.get("fulljournalname"),
                    url=f"https://pubmed.ncbi.nlm.nih.gov/{pid}/",
                )
            )
        return papers


class COREProvider(BaseProvider):
    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        headers: dict[str, str] = {}
        if api_key := self.primary_key():
            headers["Authorization"] = f"Bearer {api_key}"
        endpoint_mode = get_env("CORE_API_ENDPOINT", "works").lower()
        endpoint = (
            "https://api.core.ac.uk/v3/search/outputs/"
            if endpoint_mode == "outputs"
            else self.spec.base_url
        )
        resp = await client.get(
            endpoint,
            params={"q": query, "limit": limit},
            headers=headers,
        )
        resp.raise_for_status()
        papers: list[PaperRecord] = []
        for item in resp.json().get("results") or []:
            authors = [a.get("name", "") for a in (item.get("authors") or []) if isinstance(a, dict) and a.get("name")]
            fulltext_urls = item.get("sourceFulltextUrls") or []
            pdf_url = item.get("downloadUrl") or (fulltext_urls[0] if fulltext_urls else None)
            papers.append(
                PaperRecord(
                    title=item.get("title") or "",
                    provider=self.spec.id,
                    authors=authors,
                    year=_safe_int(item.get("yearPublished")),
                    doi=item.get("doi"),
                    venue=item.get("publisher"),
                    abstract=item.get("abstract"),
                    url=pdf_url,
                    pdf_url=pdf_url,
                    open_access=True,
                )
            )
        return papers


class NASAADSProvider(BaseProvider):
    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        headers = {"Authorization": f"Bearer {self.primary_key()}"}
        base_url = get_env("NASA_ADS_BASE_URL", self.spec.base_url)
        if base_url.lower() == "adsabs":
            base_url = "https://api.adsabs.harvard.edu/v1/search/query"
        elif base_url.lower() == "scixplorer":
            base_url = "https://api.scixplorer.org/v1/search/query"
        resp = await client.get(
            base_url,
            params={"q": query, "rows": limit, "fl": "title,author,year,doi,pub,abstract,citation_count,bibcode"},
            headers=headers,
        )
        resp.raise_for_status()
        papers: list[PaperRecord] = []
        docs = (resp.json().get("response") or {}).get("docs") or []
        web_host = "https://ui.adsabs.harvard.edu" if "adsabs.harvard.edu" in base_url else "https://scixplorer.org"
        for doc in docs:
            if not isinstance(doc, dict):
                continue
            titles = doc.get("title") or []
            dois = doc.get("doi") or []
            bibcode = doc.get("bibcode")
            papers.append(
                PaperRecord(
                    title=titles[0] if titles else "",
                    provider=self.spec.id,
                    authors=doc.get("author") or [],
                    year=_safe_int(doc.get("year")),
                    doi=dois[0] if dois else None,
                    venue=doc.get("pub"),
                    abstract=doc.get("abstract"),
                    url=f"{web_host}/abs/{bibcode}/abstract" if bibcode else None,
                    citations=doc.get("citation_count"),
                )
            )
        return papers


class ScopusProvider(BaseProvider):
    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        headers = {"X-ELS-APIKey": self.primary_key(), "Accept": "application/json"}
        resp = await client.get(
            self.spec.base_url,
            params={"query": f"TITLE-ABS-KEY({query})", "count": limit},
            headers=headers,
        )
        resp.raise_for_status()
        entries = (resp.json().get("search-results") or {}).get("entry") or []
        papers: list[PaperRecord] = []
        for e in entries:
            if not isinstance(e, dict) or e.get("error"):
                continue
            creator = e.get("dc:creator")
            papers.append(
                PaperRecord(
                    title=e.get("dc:title") or "",
                    provider=self.spec.id,
                    authors=[creator] if creator else [],
                    year=_safe_int(e.get("prism:coverDate")),
                    doi=e.get("prism:doi"),
                    venue=e.get("prism:publicationName"),
                    url=e.get("prism:url"),
                    citations=_safe_count(e.get("citedby-count")),
                )
            )
        return papers


class SpringerNatureProvider(BaseProvider):
    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        api_mode = get_env("SPRINGER_API_MODE", "meta").lower()
        endpoint = (
            "https://api.springernature.com/openaccess/json"
            if api_mode == "openaccess"
            else self.spec.base_url
        )
        resp = await client.get(
            endpoint,
            params={"q": query, "p": limit, "api_key": self.primary_key()},
        )
        resp.raise_for_status()
        papers: list[PaperRecord] = []
        for rec in resp.json().get("records") or []:
            authors = [c.get("creator", "") for c in (rec.get("creators") or []) if isinstance(c, dict) and c.get("creator")]
            urls = rec.get("url") or []
            first_url = urls[0].get("value") if isinstance(urls, list) and urls and isinstance(urls[0], dict) else None
            papers.append(
                PaperRecord(
                    title=rec.get("title") or "",
                    provider=self.spec.id,
                    authors=authors,
                    year=_safe_int(rec.get("publicationDate")),
                    doi=rec.get("doi"),
                    venue=rec.get("publicationName"),
                    abstract=_extract_springer_abstract(rec.get("abstract")),
                    url=first_url,
                    open_access=str(rec.get("openaccess", "")).lower() == "true",
                )
            )
        return papers


class IEEEXploreProvider(BaseProvider):
    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        resp = await client.get(
            self.spec.base_url,
            params={"querytext": query, "max_records": limit, "apikey": self.primary_key()},
        )
        resp.raise_for_status()
        papers: list[PaperRecord] = []
        for art in resp.json().get("articles", []):
            raw_authors = (art.get("authors") or {}).get("authors", [])
            authors = [a.get("full_name", "") for a in raw_authors if a.get("full_name")]
            papers.append(
                PaperRecord(
                    title=art.get("title") or "",
                    provider=self.spec.id,
                    authors=authors,
                    year=_safe_int(art.get("publication_year")),
                    doi=art.get("doi"),
                    venue=art.get("publication_title"),
                    abstract=art.get("abstract"),
                    url=art.get("html_url"),
                    pdf_url=art.get("pdf_url"),
                    citations=art.get("citing_paper_count"),
                )
            )
        return papers


class GoogleScholarSerpAPIProvider(BaseProvider):
    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        resp = await client.get(
            self.spec.base_url,
            params={"engine": "google_scholar", "q": query, "num": limit, "api_key": self.primary_key()},
        )
        resp.raise_for_status()
        papers: list[PaperRecord] = []
        for item in resp.json().get("organic_results", []):
            pub_info = item.get("publication_info") or {}
            authors = [a.get("name", "") for a in pub_info.get("authors", []) if a.get("name")]
            cited = (item.get("inline_links") or {}).get("cited_by", {}).get("total")
            papers.append(
                PaperRecord(
                    title=item.get("title") or "",
                    provider=self.spec.id,
                    authors=authors,
                    venue=pub_info.get("summary"),
                    abstract=item.get("snippet"),
                    url=item.get("link"),
                    citations=cited,
                )
            )
        return papers


def _as_list(val: Any) -> list[Any]:
    if val is None:
        return []
    return val if isinstance(val, list) else [val]


class WebOfScienceProvider(BaseProvider):
    """Clarivate Web of Science API Expanded (paid subscription required)."""

    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        headers = {"X-ApiKey": self.primary_key(), "Accept": "application/json"}
        db_id = get_env("WOS_DATABASE_ID", "WOK") or "WOK"
        resp = await client.get(
            self.spec.base_url,
            params={
                "databaseId": db_id,
                "usrQuery": f"TS=({query})",
                "count": limit,
                "firstRecord": 1,
            },
            headers=headers,
        )
        resp.raise_for_status()
        data = resp.json() or {}
        records_root = ((data.get("Data") or {}).get("Records") or {}).get("records") or {}
        recs = _as_list(records_root.get("REC") if isinstance(records_root, dict) else records_root)

        papers: list[PaperRecord] = []
        for rec in recs:
            if not isinstance(rec, dict):
                continue
            uid = rec.get("UID")
            static_summary = ((rec.get("static_data") or {}).get("summary") or {})
            titles_list = _as_list((static_summary.get("titles") or {}).get("title"))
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

            names = _as_list((static_summary.get("names") or {}).get("name"))
            authors = [
                str(n.get("full_name") or n.get("display_name") or "").strip()
                for n in names
                if isinstance(n, dict) and (n.get("full_name") or n.get("display_name"))
            ]
            pub_info = static_summary.get("pub_info") or {}
            if isinstance(pub_info, list):
                pub_info = pub_info[0] if pub_info and isinstance(pub_info[0], dict) else {}

            dyn = rec.get("dynamic_data") or {}
            ids_list = _as_list(((dyn.get("cluster_related") or {}).get("identifiers") or {}).get("identifier"))
            doi = next(
                (
                    str(i.get("value"))
                    for i in ids_list
                    if isinstance(i, dict) and i.get("type") in ("doi", "xref_doi") and i.get("value")
                ),
                None,
            )
            tc_list = _as_list(((dyn.get("citation_related") or {}).get("tc_list") or {}).get("silo_tc"))
            citations = _safe_count(tc_list[0].get("local_count")) if tc_list and isinstance(tc_list[0], dict) else None

            papers.append(
                PaperRecord(
                    title=title,
                    provider=self.spec.id,
                    authors=authors,
                    year=_safe_int(pub_info.get("pubyear")),
                    doi=doi,
                    venue=venue,
                    url=f"https://www.webofscience.com/wos/woscc/full-record/{uid}" if uid else None,
                    citations=citations,
                )
            )
        return papers
