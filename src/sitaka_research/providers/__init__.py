"""Academic search provider implementations and registry."""

from .registry import PROVIDERS, get_provider, list_provider_statuses, search_all

__all__ = ["PROVIDERS", "get_provider", "list_provider_statuses", "search_all"]
