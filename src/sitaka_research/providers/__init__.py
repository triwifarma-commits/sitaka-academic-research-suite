"""Academic provider implementations, base interfaces, and central async registry."""

from .base import BaseProvider, Phase2Enricher, ProviderBlockedError
from .registry import (
    PROVIDERS,
    deduplicate_papers,
    get_provider,
    list_provider_statuses,
    search_all,
)

__all__ = [
    "BaseProvider",
    "PROVIDERS",
    "Phase2Enricher",
    "ProviderBlockedError",
    "deduplicate_papers",
    "get_provider",
    "list_provider_statuses",
    "search_all",
]
