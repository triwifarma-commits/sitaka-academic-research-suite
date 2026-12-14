"""Open-archive and institutional repository providers (OpenAIRE, ERIC, HAL, Zenodo)."""

from __future__ import annotations

import html
import re
import time
from typing import Any, Optional
from urllib.parse import quote

import httpx

from ..config import get_env
from ..models import PaperRecord, ProviderSpec
from .base import BaseProvider
from .http import LoopBoundLock, build_user_agent, request_with_retry
from .parsing import clamp_limit, clean_html, first_str, safe_year

_OPENAIRE_OIDC_TOKEN_URL = (
    "https://aai.openaire.eu/auth/realms/openaire/protocol/openid-connect/token"
)
_OPENAIRE_REFRESH_URL = (
    "https://services.openaire.eu/uoa-user-management/api/users/getAccessToken"
)


def _openaire_first_url(item: dict[str, Any], doi: str | None) -> str | None:
    for inst in item.get("instances") or []:
        if not isinstance(inst, dict):
            continue
        for u in inst.get("urls") or []:
            if isinstance(u, str) and u.strip():
                return u.strip()
    item_id = str(item.get("id") or "").strip()
    if item_id:
        return f"https://explore.openaire.eu/search/result?pid={quote(item_id, safe='')}"
    return f"https://doi.org/{doi}" if doi else None


class OpenAIREProvider(BaseProvider):
    def __init__(self, spec: ProviderSpec, timeout: Optional[float] = None) -> None:
        super().__init__(spec, timeout=timeout)
        self._cached_token: str = ""
        self._cached_source: str = ""
        self._token_expires_at: float = 0.0
        self._token_lock = LoopBoundLock()

    async def _resolve_bearer_token(self, client: httpx.AsyncClient) -> str:
        client_id = get_env("OPENAIRE_CLIENT_ID")
        client_secret = get_env("OPENAIRE_CLIENT_SECRET")
        refresh_token = get_env("OPENAIRE_REFRESH_TOKEN")
        access_token = get_env("OPENAIRE_ACCESS_TOKEN")

        if not ((client_id and client_secret) or refresh_token):
            return access_token

        source = f"{client_id}:{client_secret}:{refresh_token}"
        async with self._token_lock:
            now = time.monotonic()
            if (
                self._cached_token
                and self._cached_source == source
                and now < self._token_expires_at
            ):
                return self._cached_token

            try:
                if client_id and client_secret:
                    resp = await request_with_retry(
                        client,
                        _OPENAIRE_OIDC_TOKEN_URL,
                        method="POST",
                        data={"grant_type": "client_credentials"},
                        auth=(client_id, client_secret),
                        timeout=self.timeout,
                        max_retries=1,
                        retry_delay=0.5,
                        max_wait=2.0,
                        raise_for_status=False,
                    )
                    if resp.status_code == 200:
                        payload = resp.json()
                        tok = str(payload.get("access_token") or "").strip()
                        if tok:
                            ttl = max(int(payload.get("expires_in") or 3600) - 60, 60)
                            self._cached_token = tok
                            self._cached_source = source
                            self._token_expires_at = time.monotonic() + ttl
                            return tok
                if refresh_token:
                    resp = await request_with_retry(
                        client,
                        _OPENAIRE_REFRESH_URL,
                        method="GET",
                        params={"refreshToken": refresh_token},
                        timeout=self.timeout,
                        max_retries=1,
                        retry_delay=0.5,
                        max_wait=2.0,
                        raise_for_status=False,
                    )
                    if resp.status_code == 200:
                        payload = resp.json()
                        tok = str(payload.get("access_token") or "").strip()
                        if tok:
                            ttl = max(int(payload.get("expires_in") or 3600) - 60, 60)
                            self._cached_token = tok
                            self._cached_source = source
                            self._token_expires_at = time.monotonic() + ttl
                            return tok
            except Exception:  # noqa: BLE001 - fall back to static token or anonymous 60/hr
                pass

        return access_token

    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        params = {"search": query, "pageSize": clamp_limit(limit, 100)}
        token = await self._resolve_bearer_token(client)
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        resp = await self._get(
            client,
            self.spec.base_url,
            params=params,
            headers=headers,
            allow_statuses=(401, 403) if token else (),
            raise_for_status=not bool(token),
        )
        if token and resp.status_code in (401, 403):
            async with self._token_lock:
                self._cached_token = ""
                self._token_expires_at = 0.0
            resp = await self._get(client, self.spec.base_url, params=params)
        else:
            resp.raise_for_status()

        raw_results = resp.json().get("results") or []
        if not isinstance(raw_results, list):
            return []

        papers: list[PaperRecord] = []
        for item in raw_results[:limit]:
            if not isinstance(item, dict):
                continue
            authors = [
                str(a.get("fullName") or "").strip()
                for a in (item.get("authors") or [])
                if isinstance(a, dict) and str(a.get("fullName") or "").strip()
            ]
            doi = next(
                (
                    str(p.get("value") or "").strip()
                    for p in (item.get("pids") or [])
                    if isinstance(p, dict)
                    and str(p.get("scheme") or "").lower() == "doi"
                    and str(p.get("value") or "").strip()
                ),
                None,
            )
            container = item.get("container")
            venue = (
                str(container.get("name") or "").strip() or None
                if isinstance(container, dict)
                else None
            )
            descriptions = item.get("descriptions") or []
            abstract = next(
                (
                    " ".join(str(d).split())
                    for d in descriptions
                    if isinstance(d, str) and d.strip()
                ),
                None,
            )
            access_obj = item.get("bestAccessRight")
            access_label = (
                str(access_obj.get("label") or "").upper()
                if isinstance(access_obj, dict)
                else ""
            )
            papers.append(
                PaperRecord(
                    title=str(item.get("mainTitle") or ""),
                    provider=self.spec.id,
                    authors=authors,
                    year=safe_year(item.get("publicationDate")),
                    doi=doi,
                    venue=venue,
                    abstract=abstract,
                    url=_openaire_first_url(item, doi),
                    open_access=access_label == "OPEN",
                )
            )
        return papers


_ERIC_FIELDS = "id,title,author,description,publicationdateyear,source,url,e_fulltextauth"
_ERIC_OPERATOR_RE = re.compile(r'(\b(?:AND|OR|NOT)\b|["():])')
_DOI_URL_RE = re.compile(r"^https?://(?:dx\.)?doi\.org/(.+)$", re.IGNORECASE)


def _format_eric_query(query: str) -> str:
    cleaned = query.strip()
    if not cleaned or _ERIC_OPERATOR_RE.search(cleaned):
        return cleaned
    tokens = cleaned.split()
    return " AND ".join(tokens) if len(tokens) > 1 else cleaned


class ERICProvider(BaseProvider):
    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        resp = await self._get(
            client,
            self.spec.base_url,
            params={
                "search": _format_eric_query(query),
                "rows": clamp_limit(limit, 2000),
                "format": "json",
                "fields": _ERIC_FIELDS,
            },
        )
        docs = (resp.json().get("response") or {}).get("docs") or []
        papers: list[PaperRecord] = []
        for d in docs:
            if not isinstance(d, dict):
                continue
            eric_id = str(d.get("id") or "").strip()
            raw_url = str(d.get("url") or "").strip() or None
            doi_match = _DOI_URL_RE.match(raw_url) if raw_url else None
            doi = doi_match.group(1).strip() if doi_match else None
            has_fulltext = str(d.get("e_fulltextauth") or "").strip() in {"1", "true", "True"}
            pdf_url = (
                f"https://files.eric.ed.gov/fulltext/{eric_id}.pdf"
                if (has_fulltext and eric_id)
                else None
            )
            record_url = raw_url or (f"https://eric.ed.gov/?id={eric_id}" if eric_id else None)
            raw_authors = d.get("author")
            authors = (
                [str(a) for a in raw_authors if a]
                if isinstance(raw_authors, list)
                else ([str(raw_authors)] if raw_authors else [])
            )
            desc = d.get("description")
            abstract = html.unescape(desc) if isinstance(desc, str) else None
            papers.append(
                PaperRecord(
                    title=html.unescape(str(d.get("title") or "")),
                    provider=self.spec.id,
                    authors=authors,
                    year=safe_year(d.get("publicationdateyear")),
                    doi=doi,
                    venue=d.get("source"),
                    abstract=abstract,
                    url=record_url,
                    pdf_url=pdf_url,
                    open_access=has_fulltext,
                )
            )
        return papers


class HALProvider(BaseProvider):
    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        resp = await self._get(
            client,
            self.spec.base_url,
            params={
                "q": query,
                "rows": clamp_limit(limit, 1000),
                "wt": "json",
                "fl": (
                    "title_s,authFullName_s,producedDateY_i,publicationDateY_i,doiId_s,"
                    "journalTitle_s,conferenceTitle_s,bookTitle_s,abstract_s,uri_s,"
                    "fileMain_s,files_s,openAccess_bool"
                ),
            },
        )
        docs = (resp.json().get("response") or {}).get("docs") or []
        papers: list[PaperRecord] = []
        for d in docs:
            if not isinstance(d, dict):
                continue
            pdf_url = first_str(d.get("fileMain_s")) or first_str(d.get("files_s"))
            oa_flag = d.get("openAccess_bool")
            open_access = oa_flag if isinstance(oa_flag, bool) else bool(pdf_url)
            raw_authors = d.get("authFullName_s")
            authors = (
                [str(a) for a in raw_authors if a]
                if isinstance(raw_authors, list)
                else ([str(raw_authors)] if raw_authors else [])
            )
            papers.append(
                PaperRecord(
                    title=first_str(d.get("title_s")) or "",
                    provider=self.spec.id,
                    authors=authors,
                    year=safe_year(d.get("producedDateY_i")) or safe_year(d.get("publicationDateY_i")),
                    doi=d.get("doiId_s"),
                    venue=(
                        first_str(d.get("journalTitle_s"))
                        or first_str(d.get("conferenceTitle_s"))
                        or first_str(d.get("bookTitle_s"))
                    ),
                    abstract=first_str(d.get("abstract_s")),
                    url=d.get("uri_s"),
                    pdf_url=pdf_url,
                    open_access=open_access,
                )
            )
        return papers


class ZenodoProvider(BaseProvider):
    default_timeout: float = 45.0

    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        token = get_env("ZENODO_ACCESS_TOKEN")
        max_size = 100 if token else 25
        params: dict[str, Any] = {"q": query, "size": clamp_limit(limit, max_size)}
        headers: dict[str, str] = {
            "User-Agent": build_user_agent(extra="+https://zenodo.org"),
            "Accept": "application/json",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        resp = await self._get(client, self.spec.base_url, params=params, headers=headers)
        hits = (resp.json().get("hits") or {}).get("hits") or []
        papers: list[PaperRecord] = []
        for h in hits:
            if not isinstance(h, dict):
                continue
            meta = h.get("metadata") or {}
            if not isinstance(meta, dict):
                meta = {}
            creators = meta.get("creators") or []
            authors = [
                c.get("name", "")
                for c in creators
                if isinstance(c, dict) and c.get("name")
            ]
            doi = h.get("doi") or meta.get("doi")
            links = h.get("links") or {}
            is_open = meta.get("access_right") == "open"
            pdf_url = None
            if is_open:
                for f in h.get("files") or []:
                    if not isinstance(f, dict):
                        continue
                    fname = str(f.get("key") or f.get("filename") or "").lower()
                    if fname.endswith(".pdf"):
                        f_links = f.get("links") or {}
                        pdf_url = f_links.get("self") or f_links.get("download")
                        if pdf_url:
                            break
            journal_title = (
                (meta.get("journal") or {}).get("title")
                if isinstance(meta.get("journal"), dict)
                else None
            )
            meeting_title = (
                (meta.get("meeting") or {}).get("title")
                if isinstance(meta.get("meeting"), dict)
                else None
            )
            venue = journal_title or meeting_title or "Zenodo"
            url = (
                links.get("self_html")
                or h.get("doi_url")
                or (f"https://doi.org/{doi}" if doi else None)
            )
            papers.append(
                PaperRecord(
                    title=meta.get("title") or "",
                    provider=self.spec.id,
                    authors=authors,
                    year=safe_year(meta.get("publication_date")),
                    doi=doi,
                    venue=venue,
                    abstract=clean_html(meta.get("description")),
                    url=url,
                    pdf_url=pdf_url,
                    open_access=is_open,
                )
            )
        return papers
