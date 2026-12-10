"""Tier 1: Free / Polite-Pool Academic Providers."""

from __future__ import annotations

import datetime
import xml.etree.ElementTree as ET
from typing import Any
from urllib.parse import quote

import httpx

from ..config import get_env
from ..models import PaperRecord
from .base import BaseProvider, ProviderBlockedError


def _safe_int(val: Any) -> int | None:
    try:
        return int(str(val)[:4]) if val is not None else None
    except (ValueError, TypeError):
        return None


class OpenAlexProvider(BaseProvider):
    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        params: dict[str, Any] = {"search": query, "per_page": limit}
        if email := get_env("OPENALEX_EMAIL"):
            params["mailto"] = email
        if api_key := get_env("OPENALEX_API_KEY"):
            params["api_key"] = api_key
        resp = await client.get(self.spec.base_url, params=params)
        resp.raise_for_status()
        papers: list[PaperRecord] = []
        for item in resp.json().get("results") or []:
            authors = [
                (a.get("author") or {}).get("display_name", "")
                for a in item.get("authorships") or []
                if isinstance(a, dict) and (a.get("author") or {}).get("display_name")
            ]
            oa = item.get("open_access") or {}
            loc = item.get("primary_location") or {}
            src = loc.get("source") or {}
            papers.append(
                PaperRecord(
                    title=item.get("display_name") or "",
                    provider=self.spec.id,
                    authors=authors,
                    year=_safe_int(item.get("publication_year")),
                    doi=item.get("doi"),
                    venue=src.get("display_name"),
                    url=item.get("id"),
                    pdf_url=oa.get("oa_url"),
                    citations=item.get("cited_by_count"),
                    open_access=bool(oa.get("is_oa")),
                )
            )
        return papers


class CrossrefProvider(BaseProvider):
    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        params: dict[str, Any] = {"query": query, "rows": limit}
        headers: dict[str, str] = {}
        if email := get_env("CROSSREF_EMAIL"):
            params["mailto"] = email
            headers["User-Agent"] = f"SitakaResearch/1.0 (mailto:{email})"
        mode = get_env("CROSSREF_MODE", "auto").lower()
        tier_mode = get_env("SITAKA_TIER_MODE", "balanced").lower()
        if mode in ("auto", "plus") and tier_mode != "free":
            if plus_key := get_env("CROSSREF_PLUS_API_KEY"):
                headers["crossref-api-key"] = f"Bearer {plus_key}"
        resp = await client.get(self.spec.base_url, params=params, headers=headers)
        resp.raise_for_status()
        papers: list[PaperRecord] = []
        items = (resp.json().get("message") or {}).get("items") or []
        if not isinstance(items, list):
            return []
        for item in items:
            if not isinstance(item, dict):
                continue
            raw_titles = item.get("title")
            titles = raw_titles if isinstance(raw_titles, list) else ([raw_titles] if isinstance(raw_titles, str) else [])
            raw_authors = item.get("author")
            authors_list = raw_authors if isinstance(raw_authors, list) else []
            authors = [
                f"{a.get('given', '')} {a.get('family', '')}".strip()
                for a in authors_list
                if isinstance(a, dict)
            ]
            issued_obj = item.get("issued")
            date_parts = issued_obj.get("date-parts") if isinstance(issued_obj, dict) else None
            issued = None
            if (
                isinstance(date_parts, list)
                and date_parts
                and isinstance(date_parts[0], list)
                and date_parts[0]
            ):
                issued = date_parts[0][0]
            raw_containers = item.get("container-title")
            containers = (
                raw_containers
                if isinstance(raw_containers, list)
                else ([raw_containers] if isinstance(raw_containers, str) else [])
            )
            papers.append(
                PaperRecord(
                    title=str(titles[0]) if titles else "",
                    provider=self.spec.id,
                    authors=[a for a in authors if a],
                    year=_safe_int(issued),
                    doi=item.get("DOI"),
                    venue=str(containers[0]) if containers else None,
                    url=item.get("URL"),
                    citations=item.get("is-referenced-by-count"),
                )
            )
        return papers


class ArxivProvider(BaseProvider):
    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        params = {"search_query": f"all:{query}", "start": 0, "max_results": limit}
        resp = await client.get(self.spec.base_url, params=params)
        resp.raise_for_status()
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        root = ET.fromstring(resp.text)
        papers: list[PaperRecord] = []
        for entry in root.findall("atom:entry", ns):
            title = (entry.findtext("atom:title", default="", namespaces=ns) or "").strip()
            summary = (entry.findtext("atom:summary", default="", namespaces=ns) or "").strip()
            published = entry.findtext("atom:published", default="", namespaces=ns)
            url = entry.findtext("atom:id", default="", namespaces=ns)
            authors = [
                (a.findtext("atom:name", default="", namespaces=ns) or "").strip()
                for a in entry.findall("atom:author", ns)
            ]
            pdf_url = url.replace("/abs/", "/pdf/") + ".pdf" if "/abs/" in url else None
            papers.append(
                PaperRecord(
                    title=" ".join(title.split()),
                    provider=self.spec.id,
                    authors=[a for a in authors if a],
                    year=_safe_int(published),
                    venue="arXiv",
                    abstract=" ".join(summary.split()),
                    url=url,
                    pdf_url=pdf_url,
                    open_access=True,
                )
            )
        return papers


class UnpaywallProvider(BaseProvider):
    """DOI-to-Open-Access PDF resolver (/v2/<doi>; /v2/search was retired 410 Gone)."""

    async def resolve_doi(self, doi: str, client: httpx.AsyncClient) -> str | None:
        email = get_env("UNPAYWALL_EMAIL")
        if not email or not doi:
            return None
        clean_doi = quote(doi.strip(), safe="/")
        resp = await client.get(
            f"{self.spec.base_url}/{clean_doi}",
            params={"email": email},
        )
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        data = resp.json()
        best_oa = data.get("best_oa_location") or {}
        if isinstance(best_oa, dict):
            return best_oa.get("url_for_pdf") or best_oa.get("url")
        return None

    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        # Unpaywall /v2/search returns 410 Gone; keyword search_all runs Unpaywall in Phase-2 DOI enrichment.
        return []


class EuropePMCProvider(BaseProvider):
    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        resp = await client.get(
            self.spec.base_url,
            params={"query": query, "format": "json", "pageSize": limit},
            timeout=30.0,
        )
        resp.raise_for_status()
        papers: list[PaperRecord] = []
        for item in resp.json().get("resultList", {}).get("result", []):
            author_str = item.get("authorString") or ""
            authors = [a.strip() for a in author_str.split(",") if a.strip()]
            papers.append(
                PaperRecord(
                    title=item.get("title") or "",
                    provider=self.spec.id,
                    authors=authors,
                    year=_safe_int(item.get("pubYear")),
                    doi=item.get("doi"),
                    venue=item.get("journalTitle"),
                    citations=item.get("citedByCount"),
                    open_access=item.get("isOpenAccess") == "Y",
                )
            )
        return papers


class DOAJProvider(BaseProvider):
    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        encoded_query = quote(query, safe="")
        resp = await client.get(
            f"{self.spec.base_url}/{encoded_query}",
            params={"pageSize": limit},
        )
        resp.raise_for_status()
        papers: list[PaperRecord] = []
        for item in resp.json().get("results") or []:
            bib = item.get("bibjson") or {}
            authors = [a.get("name", "") for a in (bib.get("author") or []) if isinstance(a, dict) and a.get("name")]
            doi = next(
                (i.get("id") for i in (bib.get("identifier") or []) if isinstance(i, dict) and i.get("type") == "doi"),
                None,
            )
            url = next(
                (l.get("url") for l in (bib.get("link") or []) if isinstance(l, dict) and l.get("type") == "fulltext"),
                None,
            )
            papers.append(
                PaperRecord(
                    title=bib.get("title") or "",
                    provider=self.spec.id,
                    authors=authors,
                    year=_safe_int(bib.get("year")),
                    doi=doi,
                    venue=(bib.get("journal") or {}).get("title"),
                    abstract=bib.get("abstract"),
                    url=url,
                    open_access=True,
                )
            )
        return papers


class DBLPProvider(BaseProvider):
    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        resp = await client.get(
            self.spec.base_url,
            params={"q": query, "h": limit, "format": "json"},
            headers={"User-Agent": "SitakaResearch/1.0 (+https://dblp.org)"},
        )
        content_type = (resp.headers.get("content-type") or "").lower()
        if resp.status_code == 202 or "text/html" in content_type or "not a bot" in resp.text[:300].lower():
            raise ProviderBlockedError(
                f"DBLP gated by anti-bot challenge (HTTP {resp.status_code} HTML); skipped safely."
            )
        resp.raise_for_status()
        hits = resp.json().get("result", {}).get("hits", {}).get("hit", [])
        papers: list[PaperRecord] = []
        for h in hits:
            info = h.get("info") or {}
            raw_authors = (info.get("authors") or {}).get("author", [])
            if isinstance(raw_authors, dict):
                raw_authors = [raw_authors]
            authors = [
                a.get("text", "") if isinstance(a, dict) else str(a)
                for a in raw_authors
            ]
            papers.append(
                PaperRecord(
                    title=info.get("title") or "",
                    provider=self.spec.id,
                    authors=[a for a in authors if a],
                    year=_safe_int(info.get("year")),
                    doi=info.get("doi"),
                    venue=info.get("venue"),
                    url=info.get("url"),
                )
            )
        return papers


class OpenAIREProvider(BaseProvider):
    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        resp = await client.get(
            self.spec.base_url,
            params={"keywords": query, "size": limit, "format": "json"},
        )
        resp.raise_for_status()
        response_obj = resp.json().get("response") or {}
        results_obj = response_obj.get("results") or {}
        raw_results = results_obj.get("result") if isinstance(results_obj, dict) else []
        if isinstance(raw_results, dict):
            results = [raw_results]
        elif isinstance(raw_results, list):
            results = raw_results
        else:
            results = []

        papers: list[PaperRecord] = []
        for item in results[:limit]:
            if not isinstance(item, dict):
                continue
            metadata = item.get("metadata") or {}
            oaf_entity = (metadata.get("oaf:entity") or {}) if isinstance(metadata, dict) else {}
            meta = (oaf_entity.get("oaf:result") or {}) if isinstance(oaf_entity, dict) else {}
            if not isinstance(meta, dict):
                meta = {}

            title_obj = meta.get("title")
            if isinstance(title_obj, list):
                first_title = title_obj[0] if title_obj else ""
                title = first_title.get("$", "") if isinstance(first_title, dict) else str(first_title or "")
            elif isinstance(title_obj, dict):
                title = str(title_obj.get("$", "") or "")
            else:
                title = str(title_obj or "")

            raw_creators = meta.get("creator")
            if isinstance(raw_creators, dict):
                creator_list = [raw_creators]
            elif isinstance(raw_creators, list):
                creator_list = raw_creators
            elif isinstance(raw_creators, str):
                creator_list = [raw_creators]
            else:
                creator_list = []
            authors = [
                (c.get("$", "") if isinstance(c, dict) else str(c)).strip()
                for c in creator_list
            ]

            date_obj = meta.get("dateofacceptance")
            if isinstance(date_obj, list):
                date_obj = date_obj[0] if date_obj else None
            date_val = date_obj.get("$") if isinstance(date_obj, dict) else date_obj

            papers.append(
                PaperRecord(
                    title=title,
                    provider=self.spec.id,
                    authors=[a for a in authors if a],
                    year=_safe_int(date_val),
                    open_access=True,
                )
            )
        return papers


class ERICProvider(BaseProvider):
    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        resp = await client.get(
            self.spec.base_url,
            params={"search": query, "rows": limit, "format": "json"},
        )
        resp.raise_for_status()
        docs = resp.json().get("response", {}).get("docs", [])
        papers: list[PaperRecord] = []
        for d in docs:
            papers.append(
                PaperRecord(
                    title=d.get("title") or "",
                    provider=self.spec.id,
                    authors=d.get("author") or [],
                    year=_safe_int(d.get("publicationdateyear")),
                    venue=d.get("source"),
                    abstract=d.get("description"),
                    url=d.get("url"),
                    open_access=bool(d.get("e_fulltextauth")),
                )
            )
        return papers


class HALProvider(BaseProvider):
    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        resp = await client.get(
            self.spec.base_url,
            params={
                "q": query,
                "rows": limit,
                "wt": "json",
                "fl": "title_s,authFullName_s,producedDateY_i,doiId_s,journalTitle_s,uri_s,fileMain_s",
            },
        )
        resp.raise_for_status()
        docs = resp.json().get("response", {}).get("docs", [])
        papers: list[PaperRecord] = []
        for d in docs:
            titles = d.get("title_s") or []
            papers.append(
                PaperRecord(
                    title=titles[0] if titles else "",
                    provider=self.spec.id,
                    authors=d.get("authFullName_s") or [],
                    year=_safe_int(d.get("producedDateY_i")),
                    doi=d.get("doiId_s"),
                    venue=d.get("journalTitle_s"),
                    url=d.get("uri_s"),
                    pdf_url=d.get("fileMain_s"),
                    open_access=True,
                )
            )
        return papers


class ZenodoProvider(BaseProvider):
    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        token = get_env("ZENODO_ACCESS_TOKEN")
        max_size = 100 if token else 25
        params: dict[str, Any] = {"q": query, "size": min(limit, max_size)}
        headers: dict[str, str] = {"User-Agent": "SitakaResearch/1.0 (+https://zenodo.org)"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        resp = await client.get(self.spec.base_url, params=params, headers=headers)
        resp.raise_for_status()
        hits = resp.json().get("hits", {}).get("hits", [])
        papers: list[PaperRecord] = []
        for h in hits:
            meta = h.get("metadata") or {}
            authors = [c.get("name", "") for c in meta.get("creators", []) if c.get("name")]
            papers.append(
                PaperRecord(
                    title=meta.get("title") or "",
                    provider=self.spec.id,
                    authors=authors,
                    year=_safe_int(meta.get("publication_date")),
                    doi=h.get("doi"),
                    venue="Zenodo",
                    url=(h.get("links") or {}).get("self_html"),
                    open_access=meta.get("access_right") == "open",
                )
            )
        return papers


class BioRxivProvider(BaseProvider):
    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        # bioRxiv public API filters by date interval; fetch dynamic last-365-days window.
        end_date = datetime.date.today()
        start_date = end_date - datetime.timedelta(days=365)
        resp = await client.get(
            f"{self.spec.base_url}/{start_date.isoformat()}/{end_date.isoformat()}/0"
        )
        resp.raise_for_status()
        q_lower = query.lower()
        papers: list[PaperRecord] = []
        for item in resp.json().get("collection") or []:
            title = item.get("title") or ""
            abstract = item.get("abstract") or ""
            if q_lower in title.lower() or q_lower in abstract.lower():
                authors = [a.strip() for a in (item.get("authors") or "").split(";") if a.strip()]
                doi = item.get("doi")
                papers.append(
                    PaperRecord(
                        title=title,
                        provider=self.spec.id,
                        authors=authors,
                        year=_safe_int(item.get("date")),
                        doi=doi,
                        venue="bioRxiv",
                        abstract=abstract,
                        url=f"https://doi.org/{doi}" if doi else None,
                        open_access=True,
                    )
                )
                if len(papers) >= limit:
                    break
        return papers


class DataCiteProvider(BaseProvider):
    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        resp = await client.get(
            self.spec.base_url,
            params={"query": query, "page[size]": limit},
        )
        resp.raise_for_status()
        papers: list[PaperRecord] = []
        for item in resp.json().get("data") or []:
            if not isinstance(item, dict):
                continue
            attrs = item.get("attributes") or {}
            titles = attrs.get("titles") or []
            title = ""
            if isinstance(titles, list) and titles and isinstance(titles[0], dict):
                title = titles[0].get("title") or ""
            authors = [
                c.get("name") or f"{c.get('givenName', '')} {c.get('familyName', '')}".strip()
                for c in (attrs.get("creators") or [])
                if isinstance(c, dict)
            ]
            doi = attrs.get("doi") or item.get("id")
            descriptions = attrs.get("descriptions") or []
            abstract = (
                descriptions[0].get("description")
                if isinstance(descriptions, list) and descriptions and isinstance(descriptions[0], dict)
                else None
            )
            papers.append(
                PaperRecord(
                    title=title,
                    provider=self.spec.id,
                    authors=[a for a in authors if a],
                    year=_safe_int(attrs.get("publicationYear")),
                    doi=doi,
                    venue=attrs.get("publisher"),
                    abstract=abstract,
                    url=attrs.get("url") or (f"https://doi.org/{doi}" if doi else None),
                    citations=attrs.get("citationCount"),
                    open_access=True,
                )
            )
        return papers


class PLOSProvider(BaseProvider):
    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        resp = await client.get(
            self.spec.base_url,
            params={
                "q": query,
                "rows": limit,
                "wt": "json",
                "fl": "id,title_display,author_display,publication_date,journal,abstract",
            },
        )
        resp.raise_for_status()
        docs = (resp.json().get("response") or {}).get("docs") or []
        papers: list[PaperRecord] = []
        for d in docs:
            if not isinstance(d, dict):
                continue
            doi = d.get("id")
            raw_abs = d.get("abstract")
            abstract = raw_abs[0] if isinstance(raw_abs, list) and raw_abs else (raw_abs if isinstance(raw_abs, str) else None)
            papers.append(
                PaperRecord(
                    title=d.get("title_display") or "",
                    provider=self.spec.id,
                    authors=[a for a in (d.get("author_display") or []) if isinstance(a, str)],
                    year=_safe_int(d.get("publication_date")),
                    doi=doi,
                    venue=d.get("journal"),
                    abstract=abstract,
                    url=f"https://doi.org/{doi}" if doi else None,
                    open_access=True,
                )
            )
        return papers


class PubMedCentralProvider(BaseProvider):
    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        api_key = get_env("NCBI_API_KEY")
        email = get_env("NCBI_EMAIL")
        base_params: dict[str, Any] = {"db": "pmc", "retmode": "json", "tool": "SitakaResearch"}
        if api_key:
            base_params["api_key"] = api_key
        if email:
            base_params["email"] = email

        s_resp = await client.get(
            f"{self.spec.base_url}/esearch.fcgi",
            params={**base_params, "term": query, "retmax": limit},
        )
        s_resp.raise_for_status()
        ids = (s_resp.json().get("esearchresult") or {}).get("idlist") or []
        if not ids:
            return []

        sum_resp = await client.get(
            f"{self.spec.base_url}/esummary.fcgi",
            params={**base_params, "id": ",".join(ids)},
        )
        sum_resp.raise_for_status()
        result = sum_resp.json().get("result") or {}
        papers: list[PaperRecord] = []
        for pmcid in ids:
            rec = result.get(pmcid)
            if not isinstance(rec, dict):
                continue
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
                    venue=rec.get("fulljournalname") or rec.get("source"),
                    url=f"https://pmc.ncbi.nlm.nih.gov/articles/PMC{pmcid}/",
                    pdf_url=f"https://pmc.ncbi.nlm.nih.gov/articles/PMC{pmcid}/pdf/",
                    open_access=True,
                )
            )
        return papers


class OpenCitationsProvider(BaseProvider):
    """Phase-2 DOI-to-citation-count enricher via OpenCitations Index v2."""

    async def resolve_citations(self, doi: str, client: httpx.AsyncClient) -> int | None:
        if not doi:
            return None
        clean_doi = quote(doi.strip(), safe="/")
        resp = await client.get(f"{self.spec.base_url}/doi:{clean_doi}")
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        payload = resp.json()
        if isinstance(payload, list) and payload and isinstance(payload[0], dict):
            raw_count = payload[0].get("count")
            try:
                return int(str(raw_count).strip())
            except (TypeError, ValueError):
                return None
        return None

    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        # OpenCitations v2 resolves citations by DOI in Phase-2 of search_all.
        return []
