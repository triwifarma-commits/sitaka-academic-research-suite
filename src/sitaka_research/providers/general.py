"""General scholarly catalogs and DOI registry providers (OpenAlex, Crossref, DOAJ, DBLP, DataCite)."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

import httpx

from ..config import get_env, get_mode, get_tier_mode
from ..models import PaperRecord, normalize_issn
from .base import BaseProvider, ProviderBlockedError
from .http import build_user_agent
from .parsing import clamp_limit, clean_html, format_page_range, safe_count, safe_year


def _reconstruct_openalex_abstract(inverted_index: Any) -> str | None:
    """Reconstruct verbatim abstract text from OpenAlex's abstract_inverted_index."""
    if not isinstance(inverted_index, dict) or not inverted_index:
        return None
    positioned: list[tuple[int, str]] = []
    for word, positions in inverted_index.items():
        if not isinstance(word, str) or not isinstance(positions, list):
            continue
        for pos in positions:
            if isinstance(pos, int) and not isinstance(pos, bool) and pos >= 0:
                positioned.append((pos, word))
    if not positioned:
        return None
    positioned.sort(key=lambda pair: pair[0])
    return " ".join(word for _, word in positioned).strip() or None


def build_openalex_params(extra: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build OpenAlex query params including optional legacy mailto and api_key."""
    params: dict[str, Any] = dict(extra) if extra else {}
    if email := get_env("OPENALEX_EMAIL"):
        # Legacy optional param; OpenAlex deprecated polite pool in favor of api_key.
        params["mailto"] = email
    if api_key := get_env("OPENALEX_API_KEY"):
        params["api_key"] = api_key
    return params


def _extract_issns(*values: Any) -> list[str]:
    """Return all deduplicated valid normalized ISSNs from string or list values."""
    found: list[str] = []
    for value in values:
        candidates = value if isinstance(value, list) else [value]
        for candidate in candidates:
            if isinstance(candidate, str):
                normalized = normalize_issn(candidate)
                if normalized and normalized not in found:
                    found.append(normalized)
    return found


def parse_openalex_work(item: dict[str, Any], provider_id: str = "openalex") -> PaperRecord:
    """Normalize one OpenAlex work JSON object into a PaperRecord."""
    authors = [
        (a.get("author") or {}).get("display_name", "")
        for a in item.get("authorships") or []
        if isinstance(a, dict) and (a.get("author") or {}).get("display_name")
    ]
    oa = item.get("open_access") or {}
    loc = item.get("primary_location") or {}
    src = loc.get("source") or {}
    ids = item.get("ids") if isinstance(item.get("ids"), dict) else {}
    biblio = item.get("biblio") if isinstance(item.get("biblio"), dict) else {}
    pages = format_page_range(biblio.get("first_page"), biblio.get("last_page"))
    raw_retracted = item.get("is_retracted")
    abstract = _reconstruct_openalex_abstract(item.get("abstract_inverted_index"))
    oa_issns = _extract_issns(src.get("issn_l"), src.get("issn")) if isinstance(src, dict) else []
    return PaperRecord(
        title=item.get("display_name") or item.get("title") or "",
        provider=provider_id,
        authors=authors,
        year=safe_year(item.get("publication_year")),
        doi=item.get("doi"),
        venue=src.get("display_name") if isinstance(src, dict) else None,
        issn=oa_issns[0] if oa_issns else None,
        issns=oa_issns,
        abstract=abstract,
        url=item.get("id"),
        pdf_url=oa.get("oa_url"),
        citations=item.get("cited_by_count"),
        open_access=bool(oa.get("is_oa")),
        pmid=ids.get("pmid"),
        pmcid=ids.get("pmcid"),
        volume=biblio.get("volume"),
        issue=biblio.get("issue"),
        pages=pages,
        publisher=src.get("host_organization_name") if isinstance(src, dict) else None,
        publication_type=item.get("type"),
        is_retracted=raw_retracted if isinstance(raw_retracted, bool) else None,
    )


def extract_crossref_notices(item: dict[str, Any]) -> list[dict[str, str]]:
    """Extract retraction, expression-of-concern, or correction notices from a Crossref work."""
    notices: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    raw_updates = item.get("update-to")
    if isinstance(raw_updates, list):
        for upd in raw_updates:
            if not isinstance(upd, dict):
                continue
            utype = str(upd.get("type") or "").strip().lower()
            label = str(upd.get("label") or utype).strip()
            target = str(upd.get("DOI") or "").strip()
            if utype in (
                "retraction",
                "expression_of_concern",
                "expression-of-concern",
                "correction",
                "corrigendum",
                "erratum",
            ):
                key = (utype, target)
                if key not in seen:
                    seen.add(key)
                    notices.append({"type": utype, "label": label, "doi": target, "source": "crossref"})
    relation = item.get("relation") if isinstance(item.get("relation"), dict) else {}
    for rel_key, norm_type in (
        ("is-retracted-by", "retraction"),
        ("has-expression-of-concern", "expression_of_concern"),
        ("is-updated-by", "update"),
    ):
        entries = relation.get(rel_key)
        if not isinstance(entries, list):
            continue
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            target = str(entry.get("id") or "").strip()
            key = (norm_type, target)
            if key not in seen:
                seen.add(key)
                notices.append({"type": norm_type, "label": rel_key, "doi": target, "source": "crossref"})
    return notices


def build_crossref_request_options(
    extra_params: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, str]]:
    """Build Crossref query params and Polite/Plus auth headers."""
    params: dict[str, Any] = dict(extra_params) if extra_params else {}
    headers: dict[str, str] = {}
    if email := get_env("CROSSREF_EMAIL"):
        params["mailto"] = email
        headers["User-Agent"] = build_user_agent(email)
    mode = get_mode("CROSSREF_MODE")
    if mode in ("auto", "plus") and get_tier_mode() != "free":
        if plus_key := get_env("CROSSREF_PLUS_API_KEY"):
            headers["crossref-api-key"] = f"Bearer {plus_key}"
    return params, headers


def parse_crossref_work(item: dict[str, Any], provider_id: str = "crossref") -> PaperRecord:
    """Normalize one Crossref work JSON object into a PaperRecord."""
    raw_titles = item.get("title")
    titles = raw_titles if isinstance(raw_titles, list) else ([raw_titles] if isinstance(raw_titles, str) else [])
    raw_authors = item.get("author")
    authors_list = raw_authors if isinstance(raw_authors, list) else []
    authors = [
        f"{a.get('given', '')} {a.get('family', '')}".strip() or str(a.get("name") or "").strip()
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
    notices = extract_crossref_notices(item)
    is_retracted: bool | None = (
        True if any(n.get("type") == "retraction" for n in notices) else None
    )
    cr_issns = _extract_issns(item.get("ISSN"))
    return PaperRecord(
        title=str(titles[0]) if titles else "",
        provider=provider_id,
        authors=[a for a in authors if a],
        year=safe_year(issued),
        doi=item.get("DOI"),
        venue=str(containers[0]) if containers else None,
        issn=cr_issns[0] if cr_issns else None,
        issns=cr_issns,
        abstract=clean_html(item.get("abstract")),
        url=item.get("URL"),
        citations=item.get("is-referenced-by-count"),
        volume=item.get("volume"),
        issue=item.get("issue"),
        pages=item.get("page"),
        publisher=item.get("publisher"),
        publication_type=item.get("type"),
        is_retracted=is_retracted,
    )


def _extract_datacite_title(titles: Any) -> str:
    """Prefer primary title (without titleType) from DataCite titles array."""
    if not isinstance(titles, list):
        return ""
    fallback = ""
    for item in titles:
        if not isinstance(item, dict):
            continue
        txt = clean_html(item.get("title")) or str(item.get("title") or "").strip()
        if not txt:
            continue
        if not item.get("titleType"):
            return txt
        if not fallback:
            fallback = txt
    return fallback


def _extract_datacite_abstract(descriptions: Any) -> str | None:
    """Prefer Abstract descriptionType from DataCite descriptions array, stripped of HTML."""
    if not isinstance(descriptions, list):
        return None
    fallback: str | None = None
    for item in descriptions:
        if not isinstance(item, dict):
            continue
        cleaned = clean_html(item.get("description"))
        if not cleaned:
            continue
        dtype = str(item.get("descriptionType") or "").strip().lower()
        if dtype == "abstract":
            return cleaned
        if fallback is None:
            fallback = cleaned
    return fallback


def _extract_datacite_pdf_and_oa(attrs: dict[str, Any]) -> tuple[str | None, bool]:
    """Extract PDF URL from contentUrl and open-access status from rightsList."""
    pdf_url: str | None = None
    raw_content_urls = attrs.get("contentUrl")
    if isinstance(raw_content_urls, str):
        raw_content_urls = [raw_content_urls]
    if isinstance(raw_content_urls, list):
        for u in raw_content_urls:
            if isinstance(u, str):
                candidate = u.strip()
                if candidate and candidate.lower().split("?", 1)[0].endswith(".pdf"):
                    pdf_url = candidate
                    break

    is_restricted = False
    for r in attrs.get("rightsList") or []:
        if not isinstance(r, dict):
            continue
        combined = " ".join(
            str(r.get(k) or "") for k in ("rightsIdentifier", "rightsUri", "rights")
        ).lower()
        if any(
            tok in combined
            for tok in ("closedaccess", "closed access", "embargoedaccess", "embargoed access")
        ):
            is_restricted = True
            break

    return pdf_url, (not is_restricted) or bool(pdf_url)


def build_datacite_headers() -> dict[str, str]:
    """Build DataCite JSON:API headers with identified contact User-Agent when available."""
    email = get_env("CROSSREF_EMAIL") or get_env("UNPAYWALL_EMAIL") or get_env("NCBI_EMAIL")
    return {
        "User-Agent": build_user_agent(email),
        "Accept": "application/vnd.api+json, application/json",
    }


def parse_datacite_item(item: dict[str, Any], provider_id: str = "datacite") -> PaperRecord | None:
    """Normalize one DataCite JSON:API work object into a PaperRecord."""
    if not isinstance(item, dict):
        return None
    attrs = item.get("attributes") or {}
    if not isinstance(attrs, dict):
        return None
    authors = [
        c.get("name") or f"{c.get('givenName', '')} {c.get('familyName', '')}".strip()
        for c in (attrs.get("creators") or [])
        if isinstance(c, dict)
    ]
    doi = attrs.get("doi") or item.get("id")
    container = attrs.get("container")
    container_title = (
        str(container.get("title")).strip()
        if isinstance(container, dict) and container.get("title")
        else None
    )
    container_volume = (
        str(container.get("volume")).strip()
        if isinstance(container, dict) and container.get("volume")
        else None
    )
    container_issue = (
        str(container.get("issue")).strip()
        if isinstance(container, dict) and container.get("issue")
        else None
    )
    pages = (
        format_page_range(container.get("firstPage"), container.get("lastPage"))
        if isinstance(container, dict)
        else None
    )
    pdf_url, is_oa = _extract_datacite_pdf_and_oa(attrs)
    types_obj = attrs.get("types")
    pub_type = (
        str(types_obj.get("resourceTypeGeneral") or types_obj.get("citeproc") or "").strip() or None
        if isinstance(types_obj, dict)
        else None
    )
    publisher = attrs.get("publisher")
    if isinstance(publisher, dict):
        publisher = publisher.get("name")
    return PaperRecord(
        title=_extract_datacite_title(attrs.get("titles")),
        provider=provider_id,
        authors=[a for a in authors if a],
        year=safe_year(attrs.get("publicationYear")),
        doi=doi,
        venue=container_title or (str(publisher).strip() if publisher else None),
        abstract=_extract_datacite_abstract(attrs.get("descriptions")),
        url=attrs.get("url") or (f"https://doi.org/{doi}" if doi else None),
        pdf_url=pdf_url,
        citations=safe_count(attrs.get("citationCount")),
        open_access=is_oa,
        volume=container_volume,
        issue=container_issue,
        pages=pages,
        publisher=str(publisher).strip() if publisher else None,
        publication_type=pub_type,
    )


class OpenAlexProvider(BaseProvider):
    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        params = build_openalex_params({"search": query, "per_page": clamp_limit(limit, 100)})
        resp = await self._get(client, self.spec.base_url, params=params)
        return [
            parse_openalex_work(item, provider_id=self.spec.id)
            for item in (resp.json().get("results") or [])
            if isinstance(item, dict)
        ]


class CrossrefProvider(BaseProvider):
    def status(self) -> str:
        cr_mode = get_mode("CROSSREF_MODE")
        if cr_mode == "plus":
            return "READY" if get_env("CROSSREF_PLUS_API_KEY") else "NEEDS_API_KEY"
        if cr_mode == "polite":
            return "READY" if get_env("CROSSREF_EMAIL") else "NEEDS_EMAIL"
        return super().status()

    def is_configured(self) -> bool:
        if get_mode("CROSSREF_MODE") == "plus":
            return bool(get_env("CROSSREF_PLUS_API_KEY"))
        return super().is_configured()

    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        params, headers = build_crossref_request_options(
            {"query": query, "rows": clamp_limit(limit, 1000)}
        )
        resp = await self._get(client, self.spec.base_url, params=params, headers=headers)
        items = (resp.json().get("message") or {}).get("items") or []
        if not isinstance(items, list):
            return []
        return [
            parse_crossref_work(item, provider_id=self.spec.id)
            for item in items
            if isinstance(item, dict)
        ]


class DOAJProvider(BaseProvider):
    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        encoded_query = quote(query, safe="")
        resp = await self._get(
            client,
            f"{self.spec.base_url}/{encoded_query}",
            params={"pageSize": limit},
            headers={"Accept": "application/json", "User-Agent": build_user_agent()},
        )
        papers: list[PaperRecord] = []
        for item in resp.json().get("results") or []:
            if not isinstance(item, dict):
                continue
            bib = item.get("bibjson") or {}
            if not isinstance(bib, dict):
                continue
            authors = [
                a.get("name", "")
                for a in (bib.get("author") or [])
                if isinstance(a, dict) and a.get("name")
            ]
            doi = next(
                (
                    i.get("id")
                    for i in (bib.get("identifier") or [])
                    if isinstance(i, dict)
                    and str(i.get("type") or "").lower() == "doi"
                    and i.get("id")
                ),
                None,
            )
            links = [
                link for link in (bib.get("link") or []) if isinstance(link, dict) and link.get("url")
            ]
            url = next(
                (
                    link.get("url")
                    for link in links
                    if str(link.get("type") or "").lower() == "fulltext"
                ),
                None,
            )
            pdf_url = next(
                (
                    link.get("url")
                    for link in links
                    if str(link.get("content_type") or "").upper() == "PDF"
                    or str(link.get("url") or "").lower().endswith(".pdf")
                ),
                None,
            )
            item_id = str(item.get("id") or "").strip()
            if not url:
                url = (
                    f"https://doaj.org/article/{item_id}"
                    if item_id
                    else (f"https://doi.org/{doi}" if doi else None)
                )
            papers.append(
                PaperRecord(
                    title=bib.get("title") or "",
                    provider=self.spec.id,
                    authors=authors,
                    year=safe_year(bib.get("year")),
                    doi=doi,
                    venue=(bib.get("journal") or {}).get("title"),
                    abstract=bib.get("abstract"),
                    url=url,
                    pdf_url=pdf_url,
                    open_access=True,
                )
            )
        return papers


class DBLPProvider(BaseProvider):
    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        resp = await self._get(
            client,
            self.spec.base_url,
            params={"q": query, "h": limit, "c": 0, "format": "json"},
            headers={"User-Agent": build_user_agent(extra="+https://dblp.org")},
            allow_statuses=(202,),
            raise_for_status=False,
        )
        content_type = (resp.headers.get("content-type") or "").lower()
        if resp.status_code == 202 or "text/html" in content_type or "not a bot" in resp.text[:300].lower():
            raise ProviderBlockedError(
                f"DBLP gated by anti-bot challenge (HTTP {resp.status_code} HTML); skipped safely.",
                http_status=resp.status_code,
            )
        resp.raise_for_status()
        raw_hits = ((resp.json().get("result") or {}).get("hits") or {}).get("hit", [])
        if isinstance(raw_hits, dict):
            hits = [raw_hits]
        elif isinstance(raw_hits, list):
            hits = raw_hits
        else:
            hits = []

        papers: list[PaperRecord] = []
        for h in hits:
            if not isinstance(h, dict):
                continue
            info = h.get("info") or {}
            if not isinstance(info, dict):
                continue
            raw_authors = (info.get("authors") or {}).get("author", [])
            if isinstance(raw_authors, dict):
                raw_authors = [raw_authors]
            elif not isinstance(raw_authors, list):
                raw_authors = []
            authors = [
                a.get("text", "") if isinstance(a, dict) else str(a)
                for a in raw_authors
            ]
            raw_ee = info.get("ee")
            ee_url = (
                str(raw_ee[0]).strip()
                if isinstance(raw_ee, list) and raw_ee
                else (str(raw_ee).strip() if isinstance(raw_ee, str) else "")
            ) or None
            pdf_url = ee_url if ee_url and ee_url.lower().endswith(".pdf") else None
            papers.append(
                PaperRecord(
                    title=info.get("title") or "",
                    provider=self.spec.id,
                    authors=[a for a in authors if a],
                    year=safe_year(info.get("year")),
                    doi=info.get("doi"),
                    venue=info.get("venue"),
                    url=info.get("url") or ee_url,
                    pdf_url=pdf_url,
                    open_access=str(info.get("access") or "").lower() == "open",
                )
            )
        return papers


class DataCiteProvider(BaseProvider):
    default_timeout: float = 30.0
    max_retries: int = 1
    retry_delay: float = 1.5
    retry_max_wait: float = 3.0
    retry_statuses: tuple[int, ...] = (429,)

    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        resp = await self._get(
            client,
            self.spec.base_url,
            params={"query": query, "page[size]": clamp_limit(limit, 1000)},
            headers=build_datacite_headers(),
        )
        papers: list[PaperRecord] = []
        for item in resp.json().get("data") or []:
            rec = parse_datacite_item(item, provider_id=self.spec.id)
            if rec is not None:
                papers.append(rec)
        return papers
