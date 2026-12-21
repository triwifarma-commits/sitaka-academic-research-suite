"""Exact-match DOI verification and multi-identifier resolution (DOI, PMID, PMCID, arXiv)."""

from __future__ import annotations

import asyncio
import difflib
import time
import xml.etree.ElementTree as ET
from typing import Any, Literal, Optional
from urllib.parse import quote

import httpx

from .citations import format_all_citations, missing_bibliographic_fields
from .config import PROVIDER_SPECS_BY_ID, redact_secrets
from .models import (
    PaperRecord,
    ProviderSearchResult,
    normalize_arxiv_id,
    normalize_doi,
    normalize_pmcid,
    normalize_pmid,
    normalize_title,
)
from .providers.biomedical import (
    build_ncbi_params,
    parse_epmc_item,
    parse_pmc_article,
    parse_pubmed_article,
)
from .providers.enrichers import OpenCitationsProvider, UnpaywallProvider
from .providers.general import (
    build_crossref_request_options,
    build_datacite_headers,
    build_openalex_params,
    extract_crossref_notices,
    parse_crossref_work,
    parse_datacite_item,
    parse_openalex_work,
)
from .providers.http import build_user_agent, request_with_retry
from .providers.preprints import parse_arxiv_feed

IdentifierType = Literal["auto", "doi", "pmid", "pmcid", "arxiv"]
VALID_ID_TYPES = ("auto", "doi", "pmid", "pmcid", "arxiv")

_TITLE_MATCH_THRESHOLD = 0.72
_RESOLVER_MAX_RETRIES = 1
_RESOLVER_RETRY_DELAY = 0.5
_RESOLVER_MAX_WAIT = 3.0
_ARXIV_USER_AGENT = build_user_agent(
    extra="https://github.com/triwifarma-commits/sitaka-academic-research-suite"
)


def detect_identifier(raw: str, id_type: str = "auto") -> tuple[Optional[str], Optional[str]]:
    """Detect and canonicalize a scholarly identifier into (id_type, canonical_id)."""
    text = str(raw or "").strip()
    kind = str(id_type or "auto").strip().lower()
    if not text:
        return None, None
    if kind not in VALID_ID_TYPES:
        raise ValueError(f"Unsupported id_type {id_type!r}. Valid: {', '.join(VALID_ID_TYPES)}.")

    if kind == "doi":
        doi = normalize_doi(text)
        return ("doi", doi) if doi else (None, None)
    if kind == "pmid":
        pmid = normalize_pmid(text)
        return ("pmid", pmid) if pmid else (None, None)
    if kind == "pmcid":
        pmcid = normalize_pmcid(text)
        return ("pmcid", pmcid) if pmcid else (None, None)
    if kind == "arxiv":
        aid = normalize_arxiv_id(text, strip_version=False)
        return ("arxiv", aid) if aid else (None, None)

    # Auto-detection precedence: DOI -> explicit PMCID -> arXiv -> explicit PMID.
    if doi := normalize_doi(text):
        return "doi", doi
    low = text.lower()
    if "pmc" in low:
        if pmcid := normalize_pmcid(text):
            return "pmcid", pmcid
    if aid := normalize_arxiv_id(text, strip_version=False):
        return "arxiv", aid
    if "pmid" in low or "pubmed" in low:
        if pmid := normalize_pmid(text):
            return "pmid", pmid
    return None, None


def _error_summary(provider_id: str, exc: Exception, start: float) -> ProviderSearchResult:
    elapsed_ms = round((time.perf_counter() - start) * 1000.0, 1)
    http_status = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
    return ProviderSearchResult(
        provider_id=provider_id,
        status="error",
        message=redact_secrets(f"{type(exc).__name__}: {exc}"),
        elapsed_ms=elapsed_ms,
        http_status=http_status,
        error_type=type(exc).__name__,
    )


async def _resolver_get(
    client: httpx.AsyncClient,
    url: str,
    *,
    params: Optional[dict[str, Any]] = None,
    headers: Optional[dict[str, str]] = None,
    timeout: Optional[float] = None,
    allow_statuses: tuple[int, ...] = (),
) -> httpx.Response:
    return await request_with_retry(
        client,
        url,
        method="GET",
        params=params,
        headers=headers,
        timeout=timeout,
        max_retries=_RESOLVER_MAX_RETRIES,
        retry_delay=_RESOLVER_RETRY_DELAY,
        max_wait=_RESOLVER_MAX_WAIT,
        allow_statuses=allow_statuses,
    )


async def _fetch_crossref_doi(
    doi: str, client: httpx.AsyncClient
) -> tuple[Optional[PaperRecord], list[dict[str, str]], ProviderSearchResult]:
    start = time.perf_counter()
    params, headers = build_crossref_request_options()
    base = PROVIDER_SPECS_BY_ID["crossref"].base_url.rstrip("/")
    url = f"{base}/{quote(doi, safe='/')}"
    try:
        resp = await _resolver_get(
            client, url, params=params, headers=headers, allow_statuses=(404,)
        )
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 1)
        if resp.status_code == 404:
            return (
                None,
                [],
                ProviderSearchResult(
                    provider_id="crossref",
                    status="ok",
                    message="DOI not found in Crossref (HTTP 404).",
                    elapsed_ms=elapsed_ms,
                    http_status=404,
                ),
            )
        msg = resp.json().get("message")
        if not isinstance(msg, dict):
            return (
                None,
                [],
                ProviderSearchResult(
                    provider_id="crossref",
                    status="ok",
                    message="Empty Crossref response.",
                    elapsed_ms=elapsed_ms,
                    http_status=resp.status_code,
                ),
            )
        notices = extract_crossref_notices(msg)
        record = parse_crossref_work(msg, provider_id="crossref")
        return (
            record,
            notices,
            ProviderSearchResult(
                provider_id="crossref",
                status="ok",
                papers=[record],
                message="Exact DOI match.",
                elapsed_ms=elapsed_ms,
                http_status=resp.status_code,
            ),
        )
    except Exception as exc:  # noqa: BLE001
        return None, [], _error_summary("crossref", exc, start)


async def _fetch_openalex_exact(
    work_key: str, client: httpx.AsyncClient
) -> tuple[Optional[PaperRecord], ProviderSearchResult]:
    start = time.perf_counter()
    params = build_openalex_params()
    base = PROVIDER_SPECS_BY_ID["openalex"].base_url.rstrip("/")
    url = f"{base}/{work_key}"
    try:
        resp = await _resolver_get(client, url, params=params, allow_statuses=(404,))
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 1)
        if resp.status_code == 404:
            return (
                None,
                ProviderSearchResult(
                    provider_id="openalex",
                    status="ok",
                    message="Identifier not found in OpenAlex (HTTP 404).",
                    elapsed_ms=elapsed_ms,
                    http_status=404,
                ),
            )
        data = resp.json()
        if not isinstance(data, dict) or not (data.get("id") or data.get("display_name")):
            return (
                None,
                ProviderSearchResult(
                    provider_id="openalex",
                    status="ok",
                    message="Empty OpenAlex response.",
                    elapsed_ms=elapsed_ms,
                    http_status=resp.status_code,
                ),
            )
        record = parse_openalex_work(data, provider_id="openalex")
        return (
            record,
            ProviderSearchResult(
                provider_id="openalex",
                status="ok",
                papers=[record],
                message="Exact work match.",
                elapsed_ms=elapsed_ms,
                http_status=resp.status_code,
            ),
        )
    except Exception as exc:  # noqa: BLE001
        return None, _error_summary("openalex", exc, start)


async def _fetch_datacite_doi(
    doi: str, client: httpx.AsyncClient
) -> tuple[Optional[PaperRecord], ProviderSearchResult]:
    start = time.perf_counter()
    headers = build_datacite_headers()
    base = PROVIDER_SPECS_BY_ID["datacite"].base_url.rstrip("/")
    url = f"{base}/{quote(doi, safe='/')}"
    try:
        resp = await _resolver_get(client, url, headers=headers, allow_statuses=(404,))
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 1)
        if resp.status_code == 404:
            return (
                None,
                ProviderSearchResult(
                    provider_id="datacite",
                    status="ok",
                    message="DOI not found in DataCite (HTTP 404).",
                    elapsed_ms=elapsed_ms,
                    http_status=404,
                ),
            )
        data = resp.json().get("data")
        record = parse_datacite_item(data, provider_id="datacite") if isinstance(data, dict) else None
        if record is None:
            return (
                None,
                ProviderSearchResult(
                    provider_id="datacite",
                    status="ok",
                    message="Empty DataCite response.",
                    elapsed_ms=elapsed_ms,
                    http_status=resp.status_code,
                ),
            )
        return (
            record,
            ProviderSearchResult(
                provider_id="datacite",
                status="ok",
                papers=[record],
                message="Exact DOI match.",
                elapsed_ms=elapsed_ms,
                http_status=resp.status_code,
            ),
        )
    except Exception as exc:  # noqa: BLE001
        return None, _error_summary("datacite", exc, start)


async def _fetch_unpaywall_doi(
    doi: str, client: httpx.AsyncClient
) -> tuple[Optional[PaperRecord], ProviderSearchResult]:
    provider = UnpaywallProvider(PROVIDER_SPECS_BY_ID["unpaywall"])
    provider.max_retries = _RESOLVER_MAX_RETRIES
    provider.retry_delay = _RESOLVER_RETRY_DELAY
    if not provider.is_configured():
        return (
            None,
            ProviderSearchResult(
                provider_id="unpaywall",
                status="skipped_missing_key",
                message=provider.missing_key_hint(),
            ),
        )
    start = time.perf_counter()
    try:
        record = await provider.fetch_doi_record(doi, client)
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 1)
        if record is None:
            return (
                None,
                ProviderSearchResult(
                    provider_id="unpaywall",
                    status="ok",
                    message="DOI not found in Unpaywall (HTTP 404).",
                    elapsed_ms=elapsed_ms,
                    http_status=404,
                ),
            )
        return (
            record,
            ProviderSearchResult(
                provider_id="unpaywall",
                status="ok",
                papers=[record],
                message="OA PDF resolved." if record.pdf_url else "No OA PDF found.",
                elapsed_ms=elapsed_ms,
                http_status=200,
            ),
        )
    except Exception as exc:  # noqa: BLE001
        return None, _error_summary("unpaywall", exc, start)


async def _fetch_opencitations_count(
    doi: str, client: httpx.AsyncClient
) -> tuple[Optional[int], ProviderSearchResult]:
    provider = OpenCitationsProvider(PROVIDER_SPECS_BY_ID["opencitations"])
    provider.max_retries = _RESOLVER_MAX_RETRIES
    provider.retry_delay = _RESOLVER_RETRY_DELAY
    start = time.perf_counter()
    try:
        count = await provider.resolve_citations(doi, client)
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 1)
        msg = f"Resolved citation count: {count}." if count is not None else "No citation count available."
        return (
            count,
            ProviderSearchResult(
                provider_id="opencitations",
                status="ok",
                message=msg,
                elapsed_ms=elapsed_ms,
                http_status=200 if count is not None else None,
            ),
        )
    except Exception as exc:  # noqa: BLE001
        return None, _error_summary("opencitations", exc, start)


async def _fetch_pubmed_pmid(
    pmid: str, client: httpx.AsyncClient
) -> tuple[Optional[PaperRecord], ProviderSearchResult]:
    start = time.perf_counter()
    params: dict[str, Any] = {**build_ncbi_params("pubmed"), "id": pmid, "retmode": "xml"}
    base = PROVIDER_SPECS_BY_ID["pubmed"].base_url.rstrip("/")
    try:
        resp = await _resolver_get(client, f"{base}/efetch.fcgi", params=params)
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 1)
        root = ET.fromstring(resp.text)
        art = root.find(".//PubmedArticle")
        if art is None:
            return (
                None,
                ProviderSearchResult(
                    provider_id="pubmed",
                    status="ok",
                    message="PMID not found in PubMed.",
                    elapsed_ms=elapsed_ms,
                    http_status=resp.status_code,
                ),
            )
        _, record = parse_pubmed_article(art)
        return (
            record,
            ProviderSearchResult(
                provider_id="pubmed",
                status="ok",
                papers=[record],
                message="Exact PMID match.",
                elapsed_ms=elapsed_ms,
                http_status=resp.status_code,
            ),
        )
    except Exception as exc:  # noqa: BLE001
        return None, _error_summary("pubmed", exc, start)


async def _fetch_pmc_pmcid(
    pmcid: str, client: httpx.AsyncClient
) -> tuple[Optional[PaperRecord], ProviderSearchResult]:
    start = time.perf_counter()
    params: dict[str, Any] = {**build_ncbi_params("pmc"), "id": pmcid, "retmode": "xml"}
    base = PROVIDER_SPECS_BY_ID["pmc"].base_url.rstrip("/")
    try:
        resp = await _resolver_get(client, f"{base}/efetch.fcgi", params=params, timeout=30.0)
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 1)
        root = ET.fromstring(resp.text)
        art = root.find(".//article")
        if art is None:
            return (
                None,
                ProviderSearchResult(
                    provider_id="pmc",
                    status="ok",
                    message="PMCID not found in PMC.",
                    elapsed_ms=elapsed_ms,
                    http_status=resp.status_code,
                ),
            )
        _, record = parse_pmc_article(art)
        return (
            record,
            ProviderSearchResult(
                provider_id="pmc",
                status="ok",
                papers=[record],
                message="Exact PMCID match.",
                elapsed_ms=elapsed_ms,
                http_status=resp.status_code,
            ),
        )
    except Exception as exc:  # noqa: BLE001
        return None, _error_summary("pmc", exc, start)


async def _fetch_epmc_exact(
    query_expr: str, client: httpx.AsyncClient
) -> tuple[Optional[PaperRecord], ProviderSearchResult]:
    start = time.perf_counter()
    base = PROVIDER_SPECS_BY_ID["europe_pmc"].base_url
    try:
        resp = await _resolver_get(
            client,
            base,
            params={"query": query_expr, "format": "json", "resultType": "core", "pageSize": 3},
            timeout=30.0,
        )
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 1)
        items = (resp.json().get("resultList") or {}).get("result") or []
        first = next((item for item in items if isinstance(item, dict)), None)
        if first is None:
            return (
                None,
                ProviderSearchResult(
                    provider_id="europe_pmc",
                    status="ok",
                    message="Identifier not found in Europe PMC.",
                    elapsed_ms=elapsed_ms,
                    http_status=resp.status_code,
                ),
            )
        record = parse_epmc_item(first, provider_id="europe_pmc")
        return (
            record,
            ProviderSearchResult(
                provider_id="europe_pmc",
                status="ok",
                papers=[record],
                message="Exact identifier match.",
                elapsed_ms=elapsed_ms,
                http_status=resp.status_code,
            ),
        )
    except Exception as exc:  # noqa: BLE001
        return None, _error_summary("europe_pmc", exc, start)


async def _fetch_arxiv_exact(
    arxiv_id: str, client: httpx.AsyncClient
) -> tuple[Optional[PaperRecord], ProviderSearchResult]:
    start = time.perf_counter()
    base = PROVIDER_SPECS_BY_ID["arxiv"].base_url
    headers = {"User-Agent": _ARXIV_USER_AGENT}
    try:
        resp = await _resolver_get(
            client, base, params={"id_list": arxiv_id, "max_results": 1}, headers=headers
        )
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 1)
        papers = parse_arxiv_feed(resp.text, provider_id="arxiv")
        if not papers:
            return (
                None,
                ProviderSearchResult(
                    provider_id="arxiv",
                    status="ok",
                    message="arXiv ID not found.",
                    elapsed_ms=elapsed_ms,
                    http_status=resp.status_code,
                ),
            )
        return (
            papers[0],
            ProviderSearchResult(
                provider_id="arxiv",
                status="ok",
                papers=[papers[0]],
                message="Exact arXiv ID match.",
                elapsed_ms=elapsed_ms,
                http_status=resp.status_code,
            ),
        )
    except Exception as exc:  # noqa: BLE001
        return None, _error_summary("arxiv", exc, start)


def _merge_ordered(records: list[Optional[PaperRecord]]) -> Optional[PaperRecord]:
    merged: Optional[PaperRecord] = None
    for rec in records:
        if rec is None:
            continue
        merged = rec if merged is None else merged.merge_with(rec)
    return merged


def evaluate_metadata_mismatch(
    record: PaperRecord,
    *,
    expected_title: Optional[str] = None,
    expected_author: Optional[str] = None,
    expected_year: Optional[int] = None,
) -> dict[str, Any]:
    """Compare verified metadata against user-supplied expected claims."""
    checked = any(v is not None and str(v).strip() != "" for v in (expected_title, expected_author, expected_year))
    if not checked:
        return {"checked": False, "has_mismatch": False, "discrepancies": []}

    discrepancies: list[dict[str, Any]] = []

    if expected_title and expected_title.strip():
        exp_norm = normalize_title(expected_title)
        act_norm = record.normalized_title()
        seq_ratio = difflib.SequenceMatcher(None, exp_norm, act_norm).ratio() if exp_norm and act_norm else 0.0
        exp_tokens = set(exp_norm.split())
        act_tokens = set(act_norm.split())
        jaccard = (
            len(exp_tokens & act_tokens) / len(exp_tokens | act_tokens)
            if (exp_tokens and act_tokens)
            else 0.0
        )
        similarity = round(max(seq_ratio, jaccard), 3)
        if similarity < _TITLE_MATCH_THRESHOLD:
            discrepancies.append(
                {
                    "field": "title",
                    "expected": expected_title.strip(),
                    "actual": record.title,
                    "similarity": similarity,
                }
            )

    if expected_author and expected_author.strip():
        raw_exp = expected_author.strip()
        surname = (
            raw_exp.split(",", 1)[0].strip()
            if "," in raw_exp
            else raw_exp.split()[-1].strip()
        )
        surname_norm = normalize_title(surname)
        author_tokens = {
            tok
            for author in record.authors
            for tok in normalize_title(author).split()
        }
        if not surname_norm or surname_norm not in author_tokens:
            discrepancies.append(
                {
                    "field": "author",
                    "expected": raw_exp,
                    "actual": list(record.authors),
                }
            )

    if expected_year is not None:
        if record.year is None or abs(record.year - expected_year) > 1:
            discrepancies.append(
                {
                    "field": "year",
                    "expected": expected_year,
                    "actual": record.year,
                }
            )

    return {
        "checked": True,
        "has_mismatch": bool(discrepancies),
        "discrepancies": discrepancies,
    }


async def _probe_pdf_url(
    url: Optional[str],
    client: httpx.AsyncClient,
    *,
    timeout: float = 3.0,
) -> Optional[dict[str, Any]]:
    """Lightweight HEAD probe (GET Range fallback on 403/405) to check OA PDF reachability."""
    if not url:
        return None
    try:
        resp = await client.head(url, timeout=timeout, follow_redirects=True)
        if resp.status_code in (403, 405):
            resp = await client.get(
                url,
                headers={"Range": "bytes=0-0"},
                timeout=timeout,
                follow_redirects=True,
            )
        ctype = resp.headers.get("content-type", "").split(";", 1)[0].strip().lower() or None
        return {
            "reachable": 200 <= resp.status_code < 400,
            "http_status": resp.status_code,
            "content_type": ctype,
        }
    except Exception:  # noqa: BLE001
        return {"reachable": False, "http_status": None, "content_type": None}


def _compact_sources(summaries: list[ProviderSearchResult]) -> dict[str, list[str]]:
    """Compress verbose provider_summary entries into ok / not_found / errors lists."""
    ok: list[str] = []
    not_found: list[str] = []
    errors: list[str] = []
    for s in summaries:
        if s.status == "ok" and s.http_status == 404:
            not_found.append(s.provider_id)
        elif s.status == "ok":
            ok.append(s.provider_id)
        elif s.status != "skipped_missing_key":
            errors.append(f"{s.provider_id}:{s.error_type or s.status}")
    return {"ok": ok, "not_found": not_found, "errors": errors}


async def verify_doi(
    doi: str,
    *,
    expected_title: Optional[str] = None,
    expected_author: Optional[str] = None,
    expected_year: Optional[int] = None,
    include_citations: bool = True,
    verbose: bool = False,
    client: Optional[httpx.AsyncClient] = None,
) -> dict[str, Any]:
    """Verify a DOI against Crossref, OpenAlex, DataCite, Unpaywall, and OpenCitations."""
    canonical = normalize_doi(doi)
    if not canonical:
        payload: dict[str, Any] = {
            "status": "UNVERIFIED",
            "canonical_doi": None,
            "doi_url": None,
            "paper": None,
            "integrity": {
                "is_retracted": None,
                "retraction_source": "unavailable",
                "notices": [],
                "open_access": False,
                "oa_pdf_url": None,
                "oa_pdf_probe": None,
                "corroborating_sources": [],
                "missing_bibliographic_fields": [],
            },
            "mismatch_report": {"checked": False, "has_mismatch": False, "discrepancies": []},
            "citations": None,
            "error": f"Invalid DOI format: {doi!r}",
        }
        if verbose:
            payload["provider_summary"] = []
        else:
            payload["sources_checked"] = {"ok": [], "not_found": [], "errors": []}
        return payload

    async def _run(http: httpx.AsyncClient) -> dict[str, Any]:
        (cr_rec, cr_notices, cr_res), (oa_rec, oa_res), (dc_rec, dc_res), (up_rec, up_res), (oc_cnt, oc_res) = (
            await asyncio.gather(
                _fetch_crossref_doi(canonical, http),
                _fetch_openalex_exact(f"https://doi.org/{quote(canonical, safe='/')}", http),
                _fetch_datacite_doi(canonical, http),
                _fetch_unpaywall_doi(canonical, http),
                _fetch_opencitations_count(canonical, http),
            )
        )
        summaries = [cr_res, oa_res, dc_res, up_res, oc_res]
        merged = _merge_ordered([cr_rec, oa_rec, dc_rec, up_rec])
        if merged is None:
            payload: dict[str, Any] = {
                "status": "UNVERIFIED",
                "canonical_doi": canonical,
                "doi_url": f"https://doi.org/{canonical}",
                "paper": None,
                "integrity": {
                    "is_retracted": None,
                    "retraction_source": "unavailable",
                    "notices": [],
                    "open_access": False,
                    "oa_pdf_url": None,
                    "oa_pdf_probe": None,
                    "corroborating_sources": [],
                    "missing_bibliographic_fields": [],
                },
                "mismatch_report": {"checked": False, "has_mismatch": False, "discrepancies": []},
                "citations": None,
            }
            if verbose:
                payload["provider_summary"] = [s.to_summary_dict() for s in summaries]
            else:
                payload["sources_checked"] = _compact_sources(summaries)
            return payload

        if oc_cnt is not None:
            if merged.citations is None or oc_cnt > merged.citations:
                merged.citations = oc_cnt
            merged.add_source("opencitations")

        if cr_rec is not None and oa_rec is not None:
            retraction_source = "crossref+openalex"
        elif cr_rec is not None:
            retraction_source = "crossref"
        elif oa_rec is not None:
            retraction_source = "openalex_only"
        else:
            retraction_source = "unavailable"

        notices = list(cr_notices)
        if merged.is_retracted is True and not any(n.get("type") == "retraction" for n in notices):
            notices.append({"type": "retraction", "label": "is_retracted", "doi": canonical, "source": "openalex"})

        mismatch_report = evaluate_metadata_mismatch(
            merged,
            expected_title=expected_title,
            expected_author=expected_author,
            expected_year=expected_year,
        )

        missing = missing_bibliographic_fields(merged)
        core_complete = bool(merged.title and merged.authors and merged.year is not None)
        if merged.is_retracted is True:
            status = "RETRACTED"
        elif mismatch_report["has_mismatch"]:
            status = "METADATA_MISMATCH"
        elif core_complete:
            status = "VERIFIED"
        else:
            status = "PARTIAL"

        oa_pdf_probe = await _probe_pdf_url(merged.pdf_url, http)
        citations = format_all_citations(merged) if include_citations else None
        paper_dict = merged.to_dict()
        if not verbose:
            paper_dict.pop("sources", None)

        payload = {
            "status": status,
            "canonical_doi": canonical,
            "doi_url": f"https://doi.org/{canonical}",
            "paper": paper_dict,
            "integrity": {
                "is_retracted": merged.is_retracted,
                "retraction_source": retraction_source,
                "notices": notices,
                "open_access": bool(merged.open_access),
                "oa_pdf_url": merged.pdf_url,
                "oa_pdf_probe": oa_pdf_probe,
                "corroborating_sources": list(merged.sources),
                "missing_bibliographic_fields": missing,
            },
            "mismatch_report": mismatch_report,
            "citations": citations,
        }
        if verbose:
            payload["provider_summary"] = [s.to_summary_dict() for s in summaries]
        else:
            payload["sources_checked"] = _compact_sources(summaries)
        return payload

    if client is not None:
        return await _run(client)
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as local_client:
        return await _run(local_client)


async def resolve_identifier(
    identifier: str,
    *,
    id_type: str = "auto",
    include_citations: bool = True,
    client: Optional[httpx.AsyncClient] = None,
) -> dict[str, Any]:
    """Resolve a DOI, PMID, PMCID, or arXiv ID using exact provider endpoints."""
    detected_type, canonical = detect_identifier(identifier, id_type=id_type)
    if not detected_type or not canonical:
        return {
            "found": False,
            "id_type": None,
            "canonical_id": None,
            "paper": None,
            "citations": None,
            "provider_summary": [],
            "error": (
                f"Could not detect or validate identifier {identifier!r} (id_type={id_type!r}). "
                "Pass a DOI, PMCID (PMC...), arXiv ID, PMID URL/prefix, or set id_type explicitly."
            ),
        }

    if detected_type == "doi":
        card = await verify_doi(canonical, include_citations=include_citations, verbose=True, client=client)
        return {
            "found": card["paper"] is not None,
            "id_type": "doi",
            "canonical_id": canonical,
            "verification_status": card["status"],
            "paper": card["paper"],
            "integrity": card["integrity"],
            "citations": card["citations"],
            "provider_summary": card["provider_summary"],
        }

    async def _run(http: httpx.AsyncClient) -> dict[str, Any]:
        summaries: list[ProviderSearchResult] = []
        records: list[Optional[PaperRecord]] = []

        if detected_type == "pmid":
            (pm_rec, pm_res), (oa_rec, oa_res), (ep_rec, ep_res) = await asyncio.gather(
                _fetch_pubmed_pmid(canonical, http),
                _fetch_openalex_exact(f"pmid:{canonical}", http),
                _fetch_epmc_exact(f"EXT_ID:{canonical} AND SRC:MED", http),
            )
            records = [pm_rec, oa_rec, ep_rec]
            summaries = [pm_res, oa_res, ep_res]
        elif detected_type == "pmcid":
            (pmc_rec, pmc_res), (oa_rec, oa_res), (ep_rec, ep_res) = await asyncio.gather(
                _fetch_pmc_pmcid(canonical, http),
                _fetch_openalex_exact(f"pmcid:{canonical}", http),
                _fetch_epmc_exact(f"PMCID:{canonical}", http),
            )
            records = [pmc_rec, oa_rec, ep_rec]
            summaries = [pmc_res, oa_res, ep_res]
        elif detected_type == "arxiv":
            ax_rec, ax_res = await _fetch_arxiv_exact(canonical, http)
            records = [ax_rec]
            summaries = [ax_res]

        merged = _merge_ordered(records)
        if merged is None:
            return {
                "found": False,
                "id_type": detected_type,
                "canonical_id": canonical,
                "paper": None,
                "citations": None,
                "provider_summary": [s.to_summary_dict() for s in summaries],
            }

        # Secondary DOI enrichment when a PMID/PMCID/arXiv record reveals a published DOI.
        if discovered_doi := merged.normalized_doi():
            if detected_type == "arxiv":
                (cr_rec, _, cr_res), (oa_rec, oa_res), (up_rec, up_res), (oc_cnt, oc_res) = await asyncio.gather(
                    _fetch_crossref_doi(discovered_doi, http),
                    _fetch_openalex_exact(f"https://doi.org/{quote(discovered_doi, safe='/')}", http),
                    _fetch_unpaywall_doi(discovered_doi, http),
                    _fetch_opencitations_count(discovered_doi, http),
                )
                merged = _merge_ordered([cr_rec, oa_rec, merged, up_rec]) or merged
                summaries.extend([cr_res, oa_res, up_res, oc_res])
                if oc_cnt is not None:
                    if merged.citations is None or oc_cnt > merged.citations:
                        merged.citations = oc_cnt
                    merged.add_source("opencitations")
            else:
                enrich_tasks = []
                if not merged.pdf_url:
                    enrich_tasks.append(_fetch_unpaywall_doi(discovered_doi, http))
                if merged.citations is None:
                    enrich_tasks.append(_fetch_opencitations_count(discovered_doi, http))
                if enrich_tasks:
                    enrich_results = await asyncio.gather(*enrich_tasks)
                    idx = 0
                    if not merged.pdf_url:
                        up_rec, up_res = enrich_results[idx]
                        idx += 1
                        summaries.append(up_res)
                        if up_rec is not None:
                            merged = merged.merge_with(up_rec)
                    if merged.citations is None and idx < len(enrich_results):
                        oc_cnt, oc_res = enrich_results[idx]
                        summaries.append(oc_res)
                        if isinstance(oc_cnt, int):
                            merged.citations = oc_cnt
                            merged.add_source("opencitations")

        citations = format_all_citations(merged) if include_citations else None
        return {
            "found": True,
            "id_type": detected_type,
            "canonical_id": canonical,
            "paper": merged.to_dict(),
            "citations": citations,
            "provider_summary": [s.to_summary_dict() for s in summaries],
        }

    if client is not None:
        return await _run(client)
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as local_client:
        return await _run(local_client)
