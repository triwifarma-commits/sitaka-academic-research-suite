"""Sitaka Academic Research Suite — 25-Provider Academic Search Engine."""

from importlib.metadata import PackageNotFoundError, version

from .citations import format_all_citations, format_apa7, format_bibtex, format_chicago17, format_ris
from .resolver import detect_identifier, resolve_identifier, verify_doi

try:
    __version__ = version("sitaka-academic-research-suite")
except PackageNotFoundError:  # pragma: no cover - uninstalled source checkout fallback
    __version__ = "1.4.0"

__all__ = [
    "__version__",
    "detect_identifier",
    "format_all_citations",
    "format_apa7",
    "format_bibtex",
    "format_chicago17",
    "format_ris",
    "resolve_identifier",
    "verify_doi",
]
