"""Shared pure parsing and normalization utilities for Sitaka providers."""

from __future__ import annotations

import html
import re
from typing import Any

_TAG_RE = re.compile(r"<[^>]+>")


def safe_year(val: Any) -> int | None:
    """Extract a 4-digit year integer from a date string or integer, or return None."""
    if val is None or isinstance(val, bool):
        return None
    try:
        return int(str(val)[:4])
    except (ValueError, TypeError):
        return None


def safe_count(val: Any) -> int | None:
    """Parse a full integer count without 4-digit year truncation."""
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, int):
        return val
    try:
        cleaned = str(val).replace(",", "").strip()
        return int(cleaned) if cleaned else None
    except (ValueError, TypeError):
        return None


def clean_html(val: Any) -> str | None:
    """Strip inline HTML/JATS XML tags, unescape entities, and collapse whitespace."""
    if not isinstance(val, str) or not val.strip():
        return None
    text = _TAG_RE.sub(" ", val)
    cleaned = " ".join(html.unescape(text).split())
    return cleaned or None


def first_str(val: Any) -> str | None:
    """Return the first non-empty stripped string from a scalar or list."""
    if isinstance(val, list):
        for item in val:
            if isinstance(item, str) and item.strip():
                return item.strip()
        return None
    if isinstance(val, str) and val.strip():
        return val.strip()
    return None


def as_list(val: Any) -> list[Any]:
    """Normalize None, scalar, or list payloads into a Python list."""
    if val is None:
        return []
    return val if isinstance(val, list) else [val]


def format_page_range(first_page: Any, last_page: Any, fallback: Any = None) -> str | None:
    """Format start/end page tokens into 'first-last', single page, or fallback."""
    first = str(first_page or "").strip()
    last = str(last_page or "").strip()
    if first and last and first != last:
        return f"{first}-{last}"
    fb = str(fallback or "").strip()
    return first or last or fb or None


def clamp_limit(limit: int, maximum: int, minimum: int = 1) -> int:
    """Clamp requested page/result size into a provider's supported bounds."""
    return max(minimum, min(limit, maximum))
