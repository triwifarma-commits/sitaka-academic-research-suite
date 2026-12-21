"""Tests for zero-hallucination citation formatters (APA 7th, Chicago 17th, BibTeX)."""

from __future__ import annotations

import pytest

from sitaka_research.citations import (
    format_all_citations,
    format_apa7,
    format_bibtex,
    format_chicago17,
    format_ris,
    missing_bibliographic_fields,
    parse_author_name,
)
from sitaka_research.models import PaperRecord


def test_parse_author_name_variants() -> None:
    p1 = parse_author_name("Ada Lovelace")
    assert p1.family == "Lovelace" and p1.given == "Ada"
    assert p1.apa_name() == "Lovelace, A."

    p2 = parse_author_name("van der Waals, Johannes Diderik")
    assert p2.family == "van der Waals" and p2.apa_name() == "van der Waals, J. D."

    p3 = parse_author_name("Johannes Diderik van der Waals")
    assert p3.family == "van der Waals" and p3.apa_name() == "van der Waals, J. D."

    p4 = parse_author_name("Jean-Luc Picard Jr.")
    assert p4.family == "Picard" and p4.suffix == "Jr."
    assert p4.apa_name() == "Picard, J.-L., Jr."

    org = parse_author_name("World Health Organization")
    assert org.is_organization is True
    assert org.apa_name() == "World Health Organization"
    assert org.bibtex_name() == "{World Health Organization}"


def test_apa7_author_counts_and_zero_hallucination() -> None:
    one = PaperRecord(
        title="Analytical Engines",
        provider="crossref",
        authors=["Ada Lovelace"],
        year=1843,
        venue="Scientific Memoirs",
        volume="3",
        issue="12",
        pages="666-731",
        doi="10.1000/engines.1",
    )
    apa_one = format_apa7(one)
    assert apa_one["in_text"] == "(Lovelace, 1843)"
    assert "Lovelace, A. (1843). Analytical Engines. *Scientific Memoirs*, *3*(12), 666-731. https://doi.org/10.1000/engines.1" == apa_one["reference"]

    two = PaperRecord(
        title="Two Authors Study",
        provider="openalex",
        authors=["Ada Lovelace", "Charles Babbage"],
        year=2024,
    )
    apa_two = format_apa7(two)
    assert apa_two["in_text"] == "(Lovelace & Babbage, 2024)"
    assert "Lovelace, A., & Babbage, C. (2024)." in apa_two["reference"]

    many_22 = PaperRecord(
        title="Large Consortium Paper",
        provider="openalex",
        authors=[f"Alice Author{i}" for i in range(1, 23)],
        year=2025,
    )
    apa_22 = format_apa7(many_22)
    assert apa_22["in_text"] == "(Author1 et al., 2025)"
    assert ", ... Author22, A." in apa_22["reference"]

    minimal = PaperRecord(title="Sparse Preprint", provider="arxiv")
    apa_min = format_apa7(minimal)
    assert apa_min["in_text"] == '("Sparse Preprint", n.d.)'
    assert "(n.d.)" in apa_min["reference"]
    assert "vol" not in apa_min["reference"].lower()


def test_chicago17_and_bibtex_formatting() -> None:
    rec = PaperRecord(
        title="Retrieval & Grounding: 100% Verified",
        provider="crossref",
        authors=["Ada Lovelace", "Charles Babbage", "Grace Hopper", "Alan Turing"],
        year=2025,
        venue="Journal of Verification",
        volume="14",
        issue="2",
        pages="10-25",
        doi="10.1000/verify.2025",
        publisher="Academic Press",
        publication_type="journal-article",
    )
    ch = format_chicago17(rec)
    assert ch["full_note"].startswith('Ada Lovelace et al., "Retrieval & Grounding: 100% Verified,"')
    assert "*Journal of Verification* 14, no. 2 (2025): 10-25, https://doi.org/10.1000/verify.2025." in ch["full_note"]
    assert ch["short_note"] == 'Lovelace et al., "Retrieval & Grounding."'

    bib = format_bibtex(rec)
    assert bib.startswith("@article{lovelace2025retrieval,")
    assert r"title = {{Retrieval \& Grounding: 100\% Verified}}" in bib
    assert "pages = {10--25}" in bib
    assert "doi = {10.1000/verify.2025}" in bib
    assert missing_bibliographic_fields(rec) == []


def test_format_all_citations_subset_and_validation() -> None:
    rec = PaperRecord(title="Minimal Paper", provider="openalex", year=2023)
    res = format_all_citations(rec, styles=["apa7", "bibtex"])
    assert "apa7" in res and "bibtex" in res and "chicago17" not in res
    assert "authors" in res["missing_fields"]
    assert "doi" in res["missing_fields"]

    with pytest.raises(ValueError, match="Unsupported citation style"):
        format_all_citations(rec, styles=["mla9"])


def test_title_casing_apa_and_chicago() -> None:
    rec = PaperRecord(
        title="Understanding Brain Rot: a processual and philosophical analysis through Avicenna’s hierarchy of intellect",
        provider="openalex",
        authors=["Tri Wi Farma"],
        year=2026,
        venue="Journal of Philosophical Investigations",
        doi="10.22034/jpiut.2025.67650.4130",
    )
    apa = format_apa7(rec)
    assert "Understanding Brain Rot: A processual and philosophical analysis" in apa["reference"]

    ch = format_chicago17(rec)
    assert (
        "Understanding Brain Rot: A Processual and Philosophical Analysis through Avicenna’s Hierarchy of Intellect"
        in ch["full_note"]
    )

    bib = format_bibtex(rec)
    assert (
        "title = {{Understanding Brain Rot: a processual and philosophical analysis through Avicenna’s hierarchy of intellect}}"
        in bib
    )


def test_format_ris_complete_and_missing_fields() -> None:
    rec = PaperRecord(
        title="Retrieval & Grounding",
        provider="crossref",
        authors=["Ada Lovelace", "World Health Organization"],
        year=2025,
        venue="Journal of Verification",
        volume="14",
        issue="2",
        pages="10-25",
        doi="10.1000/verify.2025",
        publisher="Academic Press",
        publication_type="journal-article",
    )
    assert format_ris(rec).split("\n") == [
        "TY  - JOUR",
        "AU  - Lovelace, Ada",
        "AU  - World Health Organization",
        "TI  - Retrieval & Grounding",
        "T2  - Journal of Verification",
        "PY  - 2025",
        "VL  - 14",
        "IS  - 2",
        "SP  - 10",
        "EP  - 25",
        "PB  - Academic Press",
        "DO  - 10.1000/verify.2025",
        "UR  - https://doi.org/10.1000/verify.2025",
        "ER  - ",
    ]
    # Absent metadata is omitted, and a newline cannot inject an extra tag.
    minimal = PaperRecord(title="Only\nAU  - Fake, Author", provider="openalex")
    assert format_ris(minimal) == "TY  - GEN\nTI  - Only AU - Fake, Author\nER  - "
    assert format_all_citations(minimal, styles=["ris"])["ris"] == format_ris(minimal)
