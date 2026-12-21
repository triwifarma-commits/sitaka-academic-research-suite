"""Tests for exact DOI verification and multi-identifier resolution (resolver.py)."""

from __future__ import annotations

import json
import time

import httpx
import pytest

from sitaka_research.resolver import _error_summary, detect_identifier, resolve_identifier, verify_doi


def test_detect_identifier_variants() -> None:
    assert detect_identifier("https://doi.org/10.1038/Nature12373.") == ("doi", "10.1038/nature12373")
    assert detect_identifier("PMC1234567") == ("pmcid", "PMC1234567")
    assert detect_identifier("https://pmc.ncbi.nlm.nih.gov/articles/PMC7654321/") == ("pmcid", "PMC7654321")
    assert detect_identifier("arXiv:1706.03762v5") == ("arxiv", "1706.03762v5")
    assert detect_identifier("https://arxiv.org/abs/2401.12345") == ("arxiv", "2401.12345")
    assert detect_identifier("pmid:31234567") == ("pmid", "31234567")
    assert detect_identifier("https://pubmed.ncbi.nlm.nih.gov/31234567/") == ("pmid", "31234567")
    # Bare digits require explicit id_type='pmid' in auto mode.
    assert detect_identifier("31234567") == (None, None)
    assert detect_identifier("31234567", id_type="pmid") == ("pmid", "31234567")


@pytest.mark.asyncio
async def test_verify_doi_verified_merged_and_oa(monkeypatch) -> None:
    monkeypatch.setenv("UNPAYWALL_EMAIL", "researcher@example.edu")

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "api.crossref.org/works/10.1038/nature12373" in url:
            return httpx.Response(
                200,
                json={
                    "message": {
                        "DOI": "10.1038/nature12373",
                        "title": ["Nanometre-scale thermometry in a living cell"],
                        "author": [
                            {"given": "G.", "family": "Kucsko"},
                            {"given": "P. C.", "family": "Maurer"},
                        ],
                        "issued": {"date-parts": [[2013, 8, 1]]},
                        "container-title": ["Nature"],
                        "volume": "500",
                        "issue": "7460",
                        "page": "54-58",
                        "publisher": "Springer Nature",
                        "type": "journal-article",
                        "is-referenced-by-count": 900,
                    }
                },
            )
        if "api.openalex.org/works/https://doi.org/10.1038/nature12373" in url:
            return httpx.Response(
                200,
                json={
                    "id": "https://openalex.org/W2100000000",
                    "display_name": "Nanometre-scale thermometry in a living cell",
                    "publication_year": 2013,
                    "doi": "https://doi.org/10.1038/nature12373",
                    "cited_by_count": 1250,
                    "is_retracted": False,
                    "abstract_inverted_index": {"Precision": [0], "thermometry": [1], "in": [2], "cells.": [3]},
                    "authorships": [{"author": {"display_name": "Georg Kucsko"}}, {"author": {"display_name": "Peter C. Maurer"}}],
                    "open_access": {"is_oa": False, "oa_url": None},
                    "primary_location": {"source": {"display_name": "Nature", "host_organization_name": "Springer Nature"}},
                },
            )
        if "api.datacite.org/dois/" in url:
            return httpx.Response(404, json={"errors": [{"status": "404"}]})
        if "api.unpaywall.org/v2/" in url:
            return httpx.Response(
                200,
                json={
                    "doi": "10.1038/nature12373",
                    "title": "Nanometre-scale thermometry in a living cell",
                    "year": 2013,
                    "is_oa": True,
                    "best_oa_location": {"url_for_pdf": "https://oa.example.edu/nature12373.pdf"},
                },
            )
        if "api.opencitations.net/index/v2/citation-count/" in url:
            return httpx.Response(200, json=[{"count": "1300"}])
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        card = await verify_doi(
            "https://doi.org/10.1038/NATURE12373",
            expected_title="Nanometre-scale thermometry in a living cell",
            expected_author="Kucsko",
            expected_year=2013,
            client=client,
        )

    assert card["status"] == "VERIFIED"
    assert card["canonical_doi"] == "10.1038/nature12373"
    assert card["paper"]["abstract"] == "Precision thermometry in cells."
    assert card["paper"]["citations"] == 1300
    assert card["integrity"]["oa_pdf_url"] == "https://oa.example.edu/nature12373.pdf"
    assert card["integrity"]["open_access"] is True
    assert card["integrity"]["is_retracted"] is False
    assert "crossref" in card["integrity"]["corroborating_sources"]
    assert "openalex" in card["integrity"]["corroborating_sources"]
    assert "unpaywall" in card["integrity"]["corroborating_sources"]
    assert card["mismatch_report"] == {"checked": True, "has_mismatch": False, "discrepancies": []}
    assert "Kucsko" in card["citations"]["apa7"]["reference"]
    assert "@article{" in card["citations"]["bibtex"]


@pytest.mark.asyncio
async def test_verify_doi_retracted_and_mismatch() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "api.crossref.org/works/10.1000/retracted.1" in url:
            return httpx.Response(
                200,
                json={
                    "message": {
                        "DOI": "10.1000/retracted.1",
                        "title": ["Flawed Clinical Trial"],
                        "author": [{"given": "John", "family": "Doe"}],
                        "issued": {"date-parts": [[2020]]},
                        "relation": {"is-retracted-by": [{"id": "10.1000/retraction.notice"}]},
                    }
                },
            )
        if "api.crossref.org/works/10.1000/mismatch.1" in url:
            return httpx.Response(
                200,
                json={
                    "message": {
                        "DOI": "10.1000/mismatch.1",
                        "title": ["Actual Paper About Quantum Optics"],
                        "author": [{"given": "Marie", "family": "Curie"}],
                        "issued": {"date-parts": [[2022]]},
                    }
                },
            )
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        retracted = await verify_doi("10.1000/retracted.1", client=client)
        assert retracted["status"] == "RETRACTED"
        assert retracted["integrity"]["is_retracted"] is True
        assert any(n["type"] == "retraction" for n in retracted["integrity"]["notices"])

        mismatch = await verify_doi(
            "10.1000/mismatch.1",
            expected_title="Completely Unrelated Economics Paper",
            expected_author="Smith",
            expected_year=2015,
            client=client,
        )
        assert mismatch["status"] == "METADATA_MISMATCH"
        assert mismatch["mismatch_report"]["has_mismatch"] is True
        fields = {d["field"] for d in mismatch["mismatch_report"]["discrepancies"]}
        assert fields == {"title", "author", "year"}

        invalid = await verify_doi("not-a-doi", client=client)
        assert invalid["status"] == "UNVERIFIED"
        assert "Invalid DOI" in invalid["error"]


@pytest.mark.asyncio
async def test_resolve_identifier_pmid_and_arxiv_with_doi_enrichment() -> None:
    pubmed_xml = """<?xml version="1.0"?>
    <PubmedArticleSet>
      <PubmedArticle>
        <MedlineCitation>
          <PMID>31234567</PMID>
          <Article>
            <Journal>
              <Title>Clinical Pharmacology</Title>
              <JournalIssue>
                <Volume>12</Volume>
                <Issue>4</Issue>
                <PubDate><Year>2021</Year></PubDate>
              </JournalIssue>
            </Journal>
            <ArticleTitle>Ginkgo and Warfarin Interaction Review</ArticleTitle>
            <AuthorList>
              <Author><LastName>Sari</LastName><ForeName>Rina</ForeName></Author>
            </AuthorList>
          </Article>
        </MedlineCitation>
        <PubmedData>
          <ArticleIdList>
            <ArticleId IdType="pubmed">31234567</ArticleId>
            <ArticleId IdType="doi">10.1000/clinpharm.1</ArticleId>
          </ArticleIdList>
        </PubmedData>
      </PubmedArticle>
    </PubmedArticleSet>"""

    arxiv_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
      <entry>
        <id>http://arxiv.org/abs/1706.03762v7</id>
        <published>2017-06-12T17:57:34Z</published>
        <title>Attention Is All You Need</title>
        <summary>The dominant sequence transduction models...</summary>
        <author><name>Ashish Vaswani</name></author>
        <arxiv:doi>10.48550/arXiv.1706.03762</arxiv:doi>
        <link title="pdf" href="http://arxiv.org/pdf/1706.03762v7" type="application/pdf"/>
      </entry>
    </feed>"""

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "efetch.fcgi" in url and "db=pubmed" in url:
            return httpx.Response(200, text=pubmed_xml)
        if "export.arxiv.org/api/query" in url and "id_list=1706.03762" in url:
            return httpx.Response(200, text=arxiv_xml)
        if "api.openalex.org/works/https://doi.org/10.48550/arxiv.1706.03762" in url:
            return httpx.Response(
                200,
                json={
                    "id": "https://openalex.org/W2963403868",
                    "display_name": "Attention Is All You Need",
                    "publication_year": 2017,
                    "doi": "https://doi.org/10.48550/arXiv.1706.03762",
                    "cited_by_count": 120000,
                    "open_access": {"is_oa": True, "oa_url": "https://arxiv.org/pdf/1706.03762.pdf"},
                    "authorships": [{"author": {"display_name": "Ashish Vaswani"}}],
                },
            )
        if "api.opencitations.net/index/v2/citation-count/" in url:
            return httpx.Response(200, content=json.dumps([{"count": "42"}]))
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        pm_res = await resolve_identifier("pmid:31234567", client=client)
        assert pm_res["found"] is True
        assert pm_res["id_type"] == "pmid"
        assert pm_res["canonical_id"] == "31234567"
        assert pm_res["paper"]["doi"] == "10.1000/clinpharm.1"
        assert pm_res["paper"]["citations"] == 42
        assert pm_res["citations"]["apa7"]["in_text"] == "(Sari, 2021)"

        ax_res = await resolve_identifier("arXiv:1706.03762", client=client)
        assert ax_res["found"] is True
        assert ax_res["id_type"] == "arxiv"
        assert ax_res["paper"]["citations"] == 120000
        assert "openalex" in ax_res["paper"]["sources"]
        assert "arxiv" in ax_res["paper"]["sources"]


def test_error_summary_redacts_api_key_and_email_query_params() -> None:
    req = httpx.Request(
        "GET",
        "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
        "?db=pubmed&api_key=ncbi_secret_888&email=researcher@univ.edu&retmode=xml",
    )
    resp = httpx.Response(401, request=req)
    with pytest.raises(httpx.HTTPStatusError) as exc_info:
        resp.raise_for_status()
    exc = exc_info.value

    summary = _error_summary("pubmed", exc, time.perf_counter())
    assert summary.status == "error"
    assert summary.http_status == 401
    assert "ncbi_secret_888" not in summary.message
    assert "researcher@univ.edu" not in summary.message
    assert "api_key=***" in summary.message
    assert "email=***" in summary.message
    assert "db=pubmed" in summary.message


@pytest.mark.asyncio
async def test_probe_pdf_url_head_fallback_and_error() -> None:
    from sitaka_research.resolver import _probe_pdf_url

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/ok.pdf":
            return httpx.Response(200, headers={"content-type": "application/pdf; charset=utf-8"})
        if request.url.path == "/fallback.pdf":
            if request.method == "HEAD":
                return httpx.Response(405)
            return httpx.Response(206, headers={"content-type": "application/pdf"})
        raise httpx.ConnectError("connection refused", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        ok = await _probe_pdf_url("https://example.org/ok.pdf", client)
        assert ok == {"reachable": True, "http_status": 200, "content_type": "application/pdf"}

        fb = await _probe_pdf_url("https://example.org/fallback.pdf", client)
        assert fb == {"reachable": True, "http_status": 206, "content_type": "application/pdf"}

        err = await _probe_pdf_url("https://example.org/down.pdf", client)
        assert err == {"reachable": False, "http_status": None, "content_type": None}

        assert await _probe_pdf_url(None, client) is None


@pytest.mark.asyncio
async def test_verify_doi_lean_vs_verbose_and_retraction_source() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "api.crossref.org" in url:
            return httpx.Response(404)
        if "api.openalex.org" in url:
            return httpx.Response(
                200,
                json={
                    "id": "https://openalex.org/W1",
                    "display_name": "Brain Rot: a philosophical analysis",
                    "publication_year": 2026,
                    "authorships": [{"author": {"display_name": "Tri Wi Farma"}}],
                    "open_access": {"is_oa": True, "oa_url": "https://example.org/paper.pdf"},
                    "best_oa_location": {"pdf_url": "https://example.org/paper.pdf"},
                    "is_retracted": False,
                },
            )
        if "api.datacite.org" in url:
            return httpx.Response(404)
        if "api.unpaywall.org" in url:
            return httpx.Response(404)
        if "opencitations.net" in url:
            return httpx.Response(200, json=[{"count": "0"}])
        if url == "https://example.org/paper.pdf":
            return httpx.Response(200, headers={"content-type": "application/pdf"})
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        lean = await verify_doi("10.22034/jpiut.2025.67650.4130", client=client)
        assert lean["status"] == "VERIFIED"
        assert "provider_summary" not in lean
        assert "sources_checked" in lean
        assert "openalex" in lean["sources_checked"]["ok"]
        assert "crossref" in lean["sources_checked"]["not_found"]
        assert "sources" not in lean["paper"]
        assert lean["integrity"]["retraction_source"] == "openalex_only"
        assert lean["integrity"]["oa_pdf_probe"] == {
            "reachable": True,
            "http_status": 200,
            "content_type": "application/pdf",
        }

        verb = await verify_doi("10.22034/jpiut.2025.67650.4130", verbose=True, client=client)
        assert "provider_summary" in verb
        assert "sources_checked" not in verb
        assert "sources" in verb["paper"]
