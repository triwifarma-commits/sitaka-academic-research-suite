"""Backwards-compatible re-export shim for Tier-1 free/polite-pool providers.

Implementations live in domain-grouped modules (`general.py`, `biomedical.py`,
`preprints.py`, `repositories.py`, `enrichers.py`).
"""

from __future__ import annotations

from .biomedical import (
    EuropePMCProvider,
    PLOSProvider,
    PubMedCentralProvider,
    parse_epmc_item,
    parse_pmc_article,
)
from .enrichers import (
    OpenCitationsProvider,
    UnpaywallProvider,
    parse_unpaywall_record,
    pick_oa_pdf,
)
from .general import (
    CrossrefProvider,
    DataCiteProvider,
    DBLPProvider,
    DOAJProvider,
    OpenAlexProvider,
    extract_crossref_notices,
    parse_crossref_work,
    parse_datacite_item,
    parse_openalex_work,
)
from .preprints import ArxivProvider, BioRxivProvider, parse_arxiv_feed
from .repositories import (
    ERICProvider,
    HALProvider,
    OpenAIREProvider,
    ZenodoProvider,
)

# Legacy private aliases retained for backwards compatibility
_parse_pmc_article = parse_pmc_article
_pick_oa_pdf = pick_oa_pdf

__all__ = [
    "ArxivProvider",
    "BioRxivProvider",
    "CrossrefProvider",
    "DBLPProvider",
    "DOAJProvider",
    "DataCiteProvider",
    "ERICProvider",
    "EuropePMCProvider",
    "HALProvider",
    "OpenAIREProvider",
    "OpenAlexProvider",
    "OpenCitationsProvider",
    "PLOSProvider",
    "PubMedCentralProvider",
    "UnpaywallProvider",
    "ZenodoProvider",
    "_parse_pmc_article",
    "_pick_oa_pdf",
    "extract_crossref_notices",
    "parse_arxiv_feed",
    "parse_crossref_work",
    "parse_datacite_item",
    "parse_epmc_item",
    "parse_openalex_work",
    "parse_pmc_article",
    "parse_unpaywall_record",
    "pick_oa_pdf",
]
