"""Shared pytest configuration for Sitaka Academic Research Suite."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _disable_live_update_check_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    """Prevent tests from hitting the live GitHub Releases API unless explicitly enabled."""
    monkeypatch.setenv("SITAKA_NO_UPDATE_CHECK", "1")
