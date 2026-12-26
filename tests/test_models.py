"""Unit tests for Sitaka core models, canonical normalizers, merging, and serialization."""

from __future__ import annotations

from sitaka_research.models import (
    PaperRecord,
    ProviderSearchResult,
    ProviderSpec,
    normalize_arxiv_id,
    normalize_doi,
    normalize_pmcid,
    normalize_pmid,
    normalize_title,
)


def test_normalize_doi_variants_and_strict_validation() -> None:
    assert normalize_doi("https://doi.org/10.1000/ABC.123") == "10.1000/abc.123"
    assert normalize_doi("http://dx.doi.org/10.1000/xyz,") == "10.1000/xyz"
    assert normalize_doi("doi:https://doi.org/10.1000%2FTest.1.") == "10.1000/test.1"
    assert normalize_doi("<10.1000/wrapped>") == "10.1000/wrapped"
    assert normalize_doi("(10.1000/in-parens)") == "10.1000/in-parens"
    # SICI DOIs containing balanced parentheses must stay intact
    assert (
        normalize_doi("10.1002/(SICI)1097-0258(19980930)17:18<2071::AID-SIM929>3.0.CO;2-4")
        == "10.1002/(sici)1097-0258(19980930)17:18<2071::aid-sim929>3.0.co;2-4"
    )
    # Invalid / placeholder values rejected
    assert normalize_doi("") is None
    assert normalize_doi("   ") is None
    assert normalize_doi("N/A") is None
    assert normalize_doi("https://example.com/paper") is None
    assert normalize_doi(None) is None


def test_normalize_pmid_pmcid_arxiv_and_title() -> None:
    assert normalize_pmid("https://pubmed.ncbi.nlm.nih.gov/22097347/") == "22097347"
    assert normalize_pmid("PMID: 22097347 ") == "22097347"
    assert normalize_pmid(22097347) == "22097347"
    assert normalize_pmid("not-a-pmid") is None

    assert normalize_pmcid("https://pmc.ncbi.nlm.nih.gov/articles/PMC1234567/pdf/") == "PMC1234567"
    assert normalize_pmcid("pmc:1234567") == "PMC1234567"
    assert normalize_pmcid("1234567") == "PMC1234567"
    assert normalize_pmcid("PMC") is None

    assert normalize_arxiv_id("https://arxiv.org/abs/1706.03762v7") == "1706.03762"
    assert normalize_arxiv_id("https://arxiv.org/pdf/1706.03762v7.pdf", strip_version=False) == "1706.03762v7"
    assert normalize_arxiv_id("arXiv:hep-th/9901001v2") == "hep-th/9901001"
    assert normalize_arxiv_id("invalid-arxiv") is None

    assert normalize_title("  Attention, Is All You Need! (2017) ") == "attention is all you need 2017"
    assert normalize_title(None) == ""


def test_paper_record_post_init_hygiene_and_sources() -> None:
    p = PaperRecord(
        title="  Clean Title  ",
        provider=" openalex ",
        authors=[" Ada Lovelace ", "   ", "Grace Hopper"],
        doi="   ",
        venue="  ",
        sources=["crossref", "openalex", "  ", "crossref"],
    )
    assert p.title == "Clean Title"
    assert p.provider == "openalex"
    assert p.authors == ["Ada Lovelace", "Grace Hopper"]
    assert p.doi is None
    assert p.venue is None
    assert p.sources == ["openalex", "crossref"]

    p.add_source("unpaywall")
    p.add_source("unpaywall")
    assert p.sources == ["openalex", "crossref", "unpaywall"]


def test_paper_record_merge_with_non_destructive_and_sticky_retraction() -> None:
    p1 = PaperRecord(
        title="Neural Scaling Laws",
        provider="openalex",
        authors=["A. Smith"],
        year=2024,
        doi="https://doi.org/10.1000/scale.1",
        abstract="Short abstract.",
        citations=10,
        open_access=False,
        is_retracted=False,
    )
    p2 = PaperRecord(
        title="Neural Scaling Laws (Preprint)",
        provider="crossref",
        authors=["Alice Smith", "Bob Jones"],
        year=2024,
        doi="10.1000/SCALE.1",
        venue="Journal of ML",
        abstract="Much longer and more detailed abstract from second provider.",
        pdf_url="https://example.org/scale.pdf",
        citations=25,
        open_access=True,
        pmid="39000111",
        volume="12",
        issue="3",
        pages="101-120",
        publisher="Example Press",
        publication_type="journal-article",
        is_retracted=True,
    )

    merged = p1.merge_with(p2)

    # Original inputs are untouched
    assert p1.citations == 10
    assert p1.sources == ["openalex"]
    assert p1.is_retracted is False

    # Merged combines richest signals
    assert merged.provider == "openalex"
    assert merged.title == "Neural Scaling Laws"
    assert merged.authors == ["Alice Smith", "Bob Jones"]
    assert merged.venue == "Journal of ML"
    assert merged.abstract == "Much longer and more detailed abstract from second provider."
    assert merged.pdf_url == "https://example.org/scale.pdf"
    assert merged.citations == 25
    assert merged.open_access is True
    assert merged.normalized_pmid() == "39000111"
    assert merged.volume == "12"
    assert merged.issue == "3"
    assert merged.pages == "101-120"
    assert merged.publisher == "Example Press"
    assert merged.publication_type == "journal-article"
    assert merged.is_retracted is True
    assert merged.sources == ["openalex", "crossref"]


def test_paper_record_to_dict_compact_and_from_dict_roundtrip() -> None:
    p = PaperRecord(
        title="Roundtrip Paper",
        provider="pubmed",
        authors=["Jane Doe"],
        year=2025,
        doi="https://doi.org/10.1000/RT.1",
        pmid="https://pubmed.ncbi.nlm.nih.gov/445566/",
        pmcid="pmc998877",
        volume="7",
        pages="10-20",
        is_retracted=False,
    )

    full = p.to_dict()
    assert full["doi"] == "10.1000/rt.1"
    assert full["pmid"] == "445566"
    assert full["pmcid"] == "PMC998877"
    assert full["arxiv_id"] is None
    assert full["issue"] is None
    assert full["publisher"] is None
    assert full["sources"] == ["pubmed"]
    assert full["is_retracted"] is False

    compact = p.to_dict(compact=True)
    # Legacy 11 keys + sources always preserved
    for key in (
        "title",
        "authors",
        "year",
        "doi",
        "venue",
        "abstract",
        "url",
        "pdf_url",
        "citations",
        "open_access",
        "provider",
        "sources",
    ):
        assert key in compact
    # Non-null extended keys present; null extended keys omitted
    assert compact["pmid"] == "445566"
    assert compact["pmcid"] == "PMC998877"
    assert compact["volume"] == "7"
    assert compact["is_retracted"] is False
    assert "arxiv_id" not in compact
    assert "issue" not in compact
    assert "publisher" not in compact

    rebuilt = PaperRecord.from_dict(full)
    assert rebuilt == PaperRecord.from_dict(compact)
    assert rebuilt.normalized_doi() == "10.1000/rt.1"
    assert rebuilt.normalized_pmcid() == "PMC998877"

    # Legacy 11-key dict compatibility
    legacy = {
        "title": "Legacy Paper",
        "authors": ["A"],
        "year": 2020,
        "doi": "10.1000/legacy",
        "venue": None,
        "abstract": None,
        "url": None,
        "pdf_url": None,
        "citations": 5,
        "open_access": True,
        "provider": "crossref",
    }
    from_legacy = PaperRecord.from_dict(legacy)
    assert from_legacy.sources == ["crossref"]
    assert from_legacy.pmid is None
    assert from_legacy.issn is None


def test_paper_record_issn_normalization_merge_and_provider_parsers() -> None:
    from sitaka_research.models import normalize_issn
    from sitaka_research.providers.general import parse_crossref_work, parse_openalex_work

    assert normalize_issn(" 22279091 ") == "2227-9091"
    assert normalize_issn("1234-567x") == "1234-567X"
    assert normalize_issn("not-an-issn") is None

    p1 = PaperRecord(title="Risks Paper", provider="openalex", issn="bad")
    p2 = PaperRecord(title="Risks Paper", provider="crossref", issn="22279091")
    merged = p1.merge_with(p2)
    assert merged.normalized_issn() == "2227-9091"
    assert merged.to_dict(compact=True)["issn"] == "2227-9091"
    assert "issn" not in PaperRecord(title="Preprint", provider="arxiv").to_dict(compact=True)
    assert PaperRecord.from_dict(merged.to_dict()).normalized_issn() == "2227-9091"

    oa_with_issn_l = parse_openalex_work(
        {
            "display_name": "Risks Study",
            "primary_location": {"source": {"display_name": "Risks", "issn_l": "2227-9091", "issn": ["9999-9999"]}},
        }
    )
    assert oa_with_issn_l.normalized_issn() == "2227-9091"
    assert oa_with_issn_l.normalized_issns() == ["2227-9091", "9999-9999"]

    oa_fallback_list = parse_openalex_work(
        {
            "display_name": "Fallback Study",
            "primary_location": {"source": {"display_name": "Journal", "issn": ["bad", "00014273"]}},
        }
    )
    assert oa_fallback_list.normalized_issn() == "0001-4273"
    assert oa_fallback_list.normalized_issns() == ["0001-4273"]

    cr = parse_crossref_work({"title": ["CR Study"], "container-title": ["Risks"], "ISSN": ["22279091", "1111-1111"]})
    assert cr.normalized_issn() == "2227-9091"
    assert cr.normalized_issns() == ["2227-9091", "1111-1111"]

    merged = oa_fallback_list.merge_with(cr)
    assert merged.normalized_issns() == ["0001-4273", "2227-9091", "1111-1111"]
    roundtrip = PaperRecord.from_dict(merged.to_dict(compact=True))
    assert roundtrip.normalized_issns() == ["0001-4273", "2227-9091", "1111-1111"]


def test_provider_spec_and_search_result_serialization() -> None:
    spec = ProviderSpec(
        id="openalex",
        name="OpenAlex",
        tier="free",
        base_url="https://api.openalex.org/works",
        env_vars=("OPENALEX_API_KEY",),
    )
    spec_dict = spec.to_dict()
    assert spec_dict["id"] == "openalex"
    assert spec_dict["env_vars"] == ["OPENALEX_API_KEY"]

    res_ok = ProviderSearchResult(
        provider_id="openalex",
        status="ok",
        papers=[PaperRecord(title="T", provider="openalex")],
        elapsed_ms=42.56,
    )
    assert res_ok.to_summary_dict() == {
        "provider": "openalex",
        "status": "ok",
        "count": 1,
        "message": "",
        "elapsed_ms": 42.6,
    }

    res_err = ProviderSearchResult(
        provider_id="scopus",
        status="error",
        message="HTTPStatusError: 429",
        elapsed_ms=110.2,
        http_status=429,
        error_type="HTTPStatusError",
    )
    assert res_err.to_summary_dict() == {
        "provider": "scopus",
        "status": "error",
        "count": 0,
        "message": "HTTPStatusError: 429",
        "elapsed_ms": 110.2,
        "http_status": 429,
        "error_type": "HTTPStatusError",
    }
