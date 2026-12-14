"""Backwards-compatible re-export shim for API-key and hybrid academic providers.

Implementations live in `commercial.py` and `biomedical.py`.
"""

from __future__ import annotations

from .biomedical import PubMedProvider, parse_pubmed_article
from .commercial import (
    COREProvider,
    GoogleScholarSerpAPIProvider,
    IEEEXploreProvider,
    NASAADSProvider,
    ScopusProvider,
    SemanticScholarProvider,
    SpringerNatureProvider,
    WebOfScienceProvider,
)

# Legacy private alias retained for backwards compatibility
_parse_pubmed_article = parse_pubmed_article

__all__ = [
    "COREProvider",
    "GoogleScholarSerpAPIProvider",
    "IEEEXploreProvider",
    "NASAADSProvider",
    "PubMedProvider",
    "ScopusProvider",
    "SemanticScholarProvider",
    "SpringerNatureProvider",
    "WebOfScienceProvider",
    "_parse_pubmed_article",
    "parse_pubmed_article",
]
