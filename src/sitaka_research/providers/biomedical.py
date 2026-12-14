"""Biomedical & life-sciences providers (PubMed, PubMed Central, Europe PMC, PLOS)."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Any
from urllib.parse import quote

import httpx

from ..config import get_env
from ..models import PaperRecord
from .base import BaseProvider
from .parsing import clamp_limit, clean_html, format_page_range, safe_year


def build_ncbi_params(db: str) -> dict[str, Any]:
    """Build shared NCBI E-utilities query parameters (db, tool, optional api_key/email)."""
    params: dict[str, Any] = {"db": db, "tool": "SitakaResearch"}
    if api_key := get_env("NCBI_API_KEY"):
        params["api_key"] = api_key
    if email := get_env("NCBI_EMAIL"):
        params["email"] = email
    return params


def parse_pubmed_article(art: ET.Element) -> tuple[str, PaperRecord]:
    """Parse one <PubmedArticle> XML element into (pmid, PaperRecord)."""
    pmid = (art.findtext("./MedlineCitation/PMID") or "").strip()
    title_el = art.find(".//Article/ArticleTitle")
    title = " ".join("".join(title_el.itertext()).split()) if title_el is not None else ""

    authors: list[str] = []
    for au in art.findall(".//Article/AuthorList/Author"):
        last = (au.findtext("LastName") or "").strip()
        initials = (au.findtext("Initials") or "").strip()
        coll = (au.findtext("CollectiveName") or "").strip()
        name = f"{last} {initials}".strip() if last else coll
        if name:
            authors.append(name)

    year_raw = (
        art.findtext(".//Journal/JournalIssue/PubDate/Year")
        or art.findtext(".//Journal/JournalIssue/PubDate/MedlineDate")
        or art.findtext(".//Book/PubDate/Year")
    )
    venue = (
        art.findtext(".//Journal/Title") or art.findtext(".//Journal/ISOAbbreviation") or ""
    ).strip() or None

    abs_parts: list[str] = []
    for node in art.findall(".//Abstract/AbstractText"):
        txt = " ".join("".join(node.itertext()).split())
        if not txt:
            continue
        label = (node.attrib.get("Label") or "").strip()
        abs_parts.append(f"{label}: {txt}" if label else txt)
    abstract = " ".join(abs_parts) if abs_parts else None

    doi: str | None = None
    pmcid: str | None = None
    for aid in art.findall("./PubmedData/ArticleIdList/ArticleId"):
        id_type = (aid.attrib.get("IdType") or "").lower()
        val = (aid.text or "").strip()
        if id_type == "doi" and val and not doi:
            doi = val
        elif id_type == "pmc" and val and not pmcid:
            pmcid = val if val.upper().startswith("PMC") else f"PMC{val}"

    volume = (art.findtext(".//Journal/JournalIssue/Volume") or "").strip() or None
    issue = (art.findtext(".//Journal/JournalIssue/Issue") or "").strip() or None
    pages = (art.findtext(".//Article/Pagination/MedlinePgn") or "").strip() or None
    pub_types = [
        (pt.text or "").strip()
        for pt in art.findall(".//Article/PublicationTypeList/PublicationType")
        if (pt.text or "").strip()
    ]
    is_retracted: bool | None = (
        True if any(pt.lower() == "retracted publication" for pt in pub_types) else None
    )

    return pmid, PaperRecord(
        title=title,
        provider="pubmed",
        authors=authors,
        year=safe_year(year_raw),
        doi=doi,
        venue=venue,
        abstract=abstract,
        url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/" if pmid else None,
        pdf_url=f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/pdf/" if pmcid else None,
        open_access=bool(pmcid),
        pmid=pmid or None,
        pmcid=pmcid,
        volume=volume,
        issue=issue,
        pages=pages,
        publication_type=pub_types[0] if pub_types else None,
        is_retracted=is_retracted,
    )


def parse_pmc_article(art: ET.Element) -> tuple[str | None, PaperRecord]:
    """Parse one JATS <article> element from NCBI PMC efetch XML."""
    meta = art.find("./front/article-meta")
    raw_num_id: str | None = None
    pmcid: str | None = None
    pmid: str | None = None
    doi: str | None = None
    if meta is not None:
        for aid in meta.findall("./article-id"):
            id_type = (aid.attrib.get("pub-id-type") or "").strip().lower()
            val = (aid.text or "").strip()
            if not val:
                continue
            if id_type in ("pmc", "pmcid", "pmcaid") and not raw_num_id:
                stripped = val.upper().removeprefix("PMC")
                raw_num_id = stripped
                pmcid = f"PMC{stripped}"
            elif id_type == "pmid" and not pmid:
                pmid = val
            elif id_type == "doi" and not doi:
                doi = val

    title_el = meta.find("./title-group/article-title") if meta is not None else None
    title = " ".join("".join(title_el.itertext()).split()) if title_el is not None else ""

    authors: list[str] = []
    if meta is not None:
        for contrib in meta.findall("./contrib-group/contrib"):
            ctype = (contrib.attrib.get("contrib-type") or "author").strip().lower()
            if ctype != "author":
                continue
            name_el = contrib.find("./name")
            if name_el is not None:
                given = (name_el.findtext("given-names") or "").strip()
                surname = (name_el.findtext("surname") or "").strip()
                full = " ".join(part for part in (given, surname) if part)
                if full:
                    authors.append(full)
                    continue
            alt = contrib.find("./string-name") or contrib.find("./collab")
            if alt is not None:
                alt_txt = " ".join("".join(alt.itertext()).split())
                if alt_txt:
                    authors.append(alt_txt)

    year_raw: str | None = None
    if meta is not None:
        for pd in meta.findall("./pub-date"):
            yr = (pd.findtext("year") or "").strip()
            if yr:
                year_raw = yr
                break

    abs_el = meta.find("./abstract") if meta is not None else None
    abstract: str | None = None
    if abs_el is not None:
        abs_title = abs_el.find("./title")
        skip_first = (
            " ".join("".join(abs_title.itertext()).split()).lower() == "abstract"
            if abs_title is not None
            else False
        )
        chunks = [t.strip() for t in abs_el.itertext() if t.strip()]
        if skip_first and chunks and chunks[0].lower() == "abstract":
            chunks = chunks[1:]
        joined_abs = " ".join(chunks)
        abstract = joined_abs or None

    j_el = art.find("./front/journal-meta/journal-title-group/journal-title")
    venue = " ".join("".join(j_el.itertext()).split()) if j_el is not None else None
    pub_el = art.find("./front/journal-meta/publisher/publisher-name")
    publisher = " ".join("".join(pub_el.itertext()).split()) if pub_el is not None else None

    volume = (meta.findtext("./volume") or "").strip() or None if meta is not None else None
    issue = (meta.findtext("./issue") or "").strip() or None if meta is not None else None
    pages = (
        format_page_range(
            meta.findtext("./fpage"),
            meta.findtext("./lpage"),
            fallback=meta.findtext("./elocation-id"),
        )
        if meta is not None
        else None
    )
    pub_type = (art.attrib.get("article-type") or "").strip() or None
    is_retracted: bool | None = (
        True if pub_type and pub_type.lower() in ("retraction", "retracted-article") else None
    )

    return raw_num_id, PaperRecord(
        title=title,
        provider="pmc",
        authors=authors,
        year=safe_year(year_raw),
        doi=doi,
        venue=venue or None,
        abstract=abstract,
        url=f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/" if pmcid else None,
        pdf_url=f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/pdf/" if pmcid else None,
        open_access=True,
        pmid=pmid,
        pmcid=pmcid,
        volume=volume,
        issue=issue,
        pages=pages,
        publisher=publisher or None,
        publication_type=pub_type,
        is_retracted=is_retracted,
    )


def _epmc_authors(item: dict[str, Any]) -> list[str]:
    author_str = item.get("authorString") or ""
    authors = [a.strip() for a in author_str.split(",") if a.strip()]
    if authors:
        return authors
    raw_list = (item.get("authorList") or {}).get("author") or []
    if not isinstance(raw_list, list):
        return []
    return [
        str(a.get("fullName") or "").strip()
        for a in raw_list
        if isinstance(a, dict) and str(a.get("fullName") or "").strip()
    ]


def _epmc_pdf_url(item: dict[str, Any]) -> str | None:
    ft_list = (item.get("fullTextUrlList") or {}).get("fullTextUrl") or []
    if isinstance(ft_list, list):
        fallback_pdf: str | None = None
        for entry in ft_list:
            if not isinstance(entry, dict):
                continue
            if str(entry.get("documentStyle") or "").lower() != "pdf":
                continue
            url = str(entry.get("url") or "").strip()
            if not url:
                continue
            avail = str(entry.get("availabilityCode") or "").upper()
            if avail == "OA" or "open access" in str(entry.get("availability") or "").lower():
                return url
            if not fallback_pdf:
                fallback_pdf = url
        if fallback_pdf:
            return fallback_pdf
    pmcid = str(item.get("pmcid") or "").strip()
    if pmcid and item.get("hasPDF") == "Y":
        return f"https://europepmc.org/articles/{pmcid}?pdf=render"
    return None


def parse_epmc_item(item: dict[str, Any], provider_id: str = "europe_pmc") -> PaperRecord:
    """Normalize one Europe PMC result JSON dict into a PaperRecord."""
    journal_info = item.get("journalInfo") or {}
    journal_obj = journal_info.get("journal") if isinstance(journal_info, dict) else {}
    venue = item.get("journalTitle") or (
        journal_obj.get("title") if isinstance(journal_obj, dict) else None
    )
    source = str(item.get("source") or "").strip()
    item_id = str(item.get("id") or "").strip()
    doi = item.get("doi")
    url = (
        f"https://europepmc.org/article/{source}/{item_id}"
        if source and item_id
        else (f"https://doi.org/{doi}" if doi else None)
    )
    pdf_url = _epmc_pdf_url(item)
    raw_abstract = item.get("abstractText")
    abstract = " ".join(str(raw_abstract).split()) if raw_abstract else None
    pub_type = item.get("pubType")
    if not pub_type:
        pt_list = (item.get("pubTypeList") or {}).get("pubType")
        if isinstance(pt_list, list) and pt_list:
            pub_type = str(pt_list[0])
    retracted_flag = str(item.get("isRetracted") or "").strip().upper()
    is_retracted: bool | None = (
        True if retracted_flag == "Y" else (False if retracted_flag == "N" else None)
    )
    return PaperRecord(
        title=item.get("title") or "",
        provider=provider_id,
        authors=_epmc_authors(item),
        year=safe_year(item.get("pubYear")),
        doi=doi,
        venue=venue,
        abstract=abstract,
        url=url,
        pdf_url=pdf_url,
        citations=item.get("citedByCount"),
        open_access=(item.get("isOpenAccess") == "Y") or bool(pdf_url),
        pmid=item.get("pmid"),
        pmcid=item.get("pmcid"),
        volume=item.get("journalVolume")
        or (journal_info.get("volume") if isinstance(journal_info, dict) else None),
        issue=item.get("issue")
        or (journal_info.get("issue") if isinstance(journal_info, dict) else None),
        pages=item.get("pageInfo"),
        publication_type=pub_type,
        is_retracted=is_retracted,
    )


class PubMedProvider(BaseProvider):
    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        shared = build_ncbi_params("pubmed")
        s_resp = await self._get(
            client,
            f"{self.spec.base_url}/esearch.fcgi",
            params={**shared, "term": query, "retmax": clamp_limit(limit, 1000), "retmode": "json"},
        )
        ids = (s_resp.json().get("esearchresult") or {}).get("idlist") or []
        if not ids:
            return []

        f_resp = await self._get(
            client,
            f"{self.spec.base_url}/efetch.fcgi",
            params={**shared, "id": ",".join(ids), "retmode": "xml"},
        )
        root = ET.fromstring(f_resp.text)
        by_pmid: dict[str, PaperRecord] = {}
        ordered: list[PaperRecord] = []
        for art in root.findall(".//PubmedArticle"):
            pmid, record = parse_pubmed_article(art)
            if pmid:
                by_pmid[pmid] = record
            else:
                ordered.append(record)
        return [by_pmid[pid] for pid in ids if pid in by_pmid] + ordered


class PubMedCentralProvider(BaseProvider):
    default_timeout: float = 30.0
    max_retries: int = 1
    retry_delay: float = 1.5
    retry_max_wait: float = 3.0
    retry_statuses: tuple[int, ...] = (429, 503)

    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        base_params = build_ncbi_params("pmc")
        s_resp = await self._get(
            client,
            f"{self.spec.base_url}/esearch.fcgi",
            params={
                **base_params,
                "term": query,
                "retmax": clamp_limit(limit, 1000),
                "retmode": "json",
            },
        )
        ids = (s_resp.json().get("esearchresult") or {}).get("idlist") or []
        if not ids:
            return []

        f_resp = await self._get(
            client,
            f"{self.spec.base_url}/efetch.fcgi",
            params={**base_params, "id": ",".join(str(i) for i in ids), "retmode": "xml"},
        )
        root = ET.fromstring(f_resp.text)
        by_id: dict[str, PaperRecord] = {}
        ordered: list[PaperRecord] = []
        for art in root.findall(".//article"):
            raw_id, record = parse_pmc_article(art)
            if raw_id:
                by_id[raw_id] = record
            else:
                ordered.append(record)
        return [
            by_id[str(pid).upper().removeprefix("PMC")]
            for pid in ids
            if str(pid).upper().removeprefix("PMC") in by_id
        ] + ordered


class EuropePMCProvider(BaseProvider):
    default_timeout: float = 45.0

    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        resp = await self._get(
            client,
            self.spec.base_url,
            params={
                "query": query,
                "format": "json",
                "resultType": "core",
                "pageSize": clamp_limit(limit, 1000),
            },
        )
        items = (resp.json().get("resultList") or {}).get("result") or []
        if not isinstance(items, list):
            return []
        return [
            parse_epmc_item(item, provider_id=self.spec.id)
            for item in items
            if isinstance(item, dict)
        ]


class PLOSProvider(BaseProvider):
    max_retries: int = 1
    retry_delay: float = 1.5
    retry_max_wait: float = 3.0
    retry_statuses: tuple[int, ...] = (429, 503)

    async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
        resp = await self._get(
            client,
            self.spec.base_url,
            params={
                "q": query,
                "fq": "doc_type:full",
                "rows": clamp_limit(limit, 100),
                "wt": "json",
                "fl": "id,title_display,author_display,publication_date,journal,abstract",
            },
        )
        docs = (resp.json().get("response") or {}).get("docs") or []
        papers: list[PaperRecord] = []
        for d in docs:
            if not isinstance(d, dict):
                continue
            doi = str(d.get("id") or "").strip() or None
            raw_abs = d.get("abstract")
            abs_text = (
                raw_abs[0]
                if isinstance(raw_abs, list) and raw_abs
                else (raw_abs if isinstance(raw_abs, str) else None)
            )
            abstract = clean_html(abs_text)
            if doi and doi.startswith("10.1371/"):
                encoded_doi = quote(doi, safe="/")
                url = f"https://journals.plos.org/plosone/article?id={encoded_doi}"
                pdf_url = f"https://journals.plos.org/plosone/article/file?id={encoded_doi}&type=printable"
            else:
                url = f"https://doi.org/{doi}" if doi else None
                pdf_url = None
            papers.append(
                PaperRecord(
                    title=clean_html(d.get("title_display")) or str(d.get("title_display") or ""),
                    provider=self.spec.id,
                    authors=[
                        a.strip()
                        for a in (d.get("author_display") or [])
                        if isinstance(a, str) and a.strip()
                    ],
                    year=safe_year(d.get("publication_date")),
                    doi=doi,
                    venue=d.get("journal"),
                    abstract=abstract,
                    url=url,
                    pdf_url=pdf_url,
                    open_access=True,
                )
            )
        return papers
