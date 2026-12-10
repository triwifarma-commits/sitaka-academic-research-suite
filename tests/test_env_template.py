"""Verify .env.example covers every env variable declared by all 25 providers."""

from pathlib import Path

from sitaka_research.config import PROVIDER_SPECS


def test_env_example_contains_all_provider_vars() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    env_example = (repo_root / ".env.example").read_text(encoding="utf-8")
    declared_keys = {
        line.split("=", 1)[0].strip()
        for line in env_example.splitlines()
        if "=" in line and not line.lstrip().startswith("#")
    }
    expected_keys = {var for spec in PROVIDER_SPECS for var in spec.env_vars}
    missing = expected_keys - declared_keys
    assert not missing, f"Missing env vars in .env.example: {sorted(missing)}"


def test_env_example_contains_branch_and_email_vars() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    env_example = (repo_root / ".env.example").read_text(encoding="utf-8")
    declared_keys = {
        line.split("=", 1)[0].strip()
        for line in env_example.splitlines()
        if "=" in line and not line.lstrip().startswith("#")
    }
    for key in (
        "SITAKA_TIER_MODE",
        "CROSSREF_MODE",
        "SEMANTIC_SCHOLAR_MODE",
        "NCBI_EMAIL",
        "SPRINGER_API_MODE",
        "CORE_API_ENDPOINT",
        "NASA_ADS_BASE_URL",
        "WOS_DATABASE_ID",
        "SUPP_AI_DATA_DIR",
    ):
        assert key in declared_keys, f"Expected {key} in .env.example"
