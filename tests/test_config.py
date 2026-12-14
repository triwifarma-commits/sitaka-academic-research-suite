"""Unit tests for config.py dotenv loading, placeholder validation, branch modes, and catalog invariants."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from sitaka_research import config
from sitaka_research.config import (
    BRANCH_MODE_OPTIONS,
    PROVIDER_SPECS,
    PROVIDER_SPECS_BY_ID,
    _build_provider_index,
    _fallback_load_dotenv,
    get_branch_modes,
    get_env_choice,
    get_mode,
    get_tier_mode,
    is_valid_env_value,
    load_env,
    parse_dotenv_line,
)
from sitaka_research.models import ProviderSpec


def test_parse_dotenv_line_bom_export_and_key_validation() -> None:
    assert parse_dotenv_line("\ufeffOPENALEX_API_KEY=real_key_123") == ("OPENALEX_API_KEY", "real_key_123")
    assert parse_dotenv_line("export\tFOO_BAR=baz") == ("FOO_BAR", "baz")
    assert parse_dotenv_line("export   MY_KEY = value ") == ("MY_KEY", "value")
    assert parse_dotenv_line("invalid key=value") is None
    assert parse_dotenv_line("123_BAD=value") is None
    assert parse_dotenv_line("=value") is None


def test_parse_dotenv_line_comments_and_quotes() -> None:
    assert parse_dotenv_line("KEY=abc123 # inline comment") == ("KEY", "abc123")
    assert parse_dotenv_line("KEY=abc123#notacomment") == ("KEY", "abc123#notacomment")
    assert parse_dotenv_line("URL=https://api.example.edu/v1#frag") == ("URL", "https://api.example.edu/v1#frag")
    assert parse_dotenv_line("EMPTY_COMMENT=# just a comment") == ("EMPTY_COMMENT", "")
    assert parse_dotenv_line(r'ESCAPED="a\"b\\c\\\"d" # trailing') == ("ESCAPED", r'a"b\c\"d')
    assert parse_dotenv_line(r'WIN_PATH="D:\workspace\scholar\name\tab"') == ("WIN_PATH", r"D:\workspace\scholar\name\tab")
    assert parse_dotenv_line(r"RAW='a\"b\\c # kept' # trailing") == ("RAW", r'a\"b\\c # kept')


def test_fallback_load_dotenv_handles_utf8_bom(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SITAKA_BOM_KEY", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_bytes("\ufeffSITAKA_BOM_KEY=from_bom\n".encode("utf-8"))

    assert _fallback_load_dotenv(env_file, override=False) is True
    assert os.environ["SITAKA_BOM_KEY"] == "from_bom"

    env_file.write_bytes("\ufeffSITAKA_BOM_KEY=updated_bom\n".encode("utf-8"))
    _fallback_load_dotenv(env_file, override=False)
    assert os.environ["SITAKA_BOM_KEY"] == "from_bom"
    _fallback_load_dotenv(env_file, override=True)
    assert os.environ["SITAKA_BOM_KEY"] == "updated_bom"


@pytest.mark.parametrize("use_fallback", [False, True])
def test_load_env_falls_through_on_empty_and_placeholder_when_not_overriding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, use_fallback: bool
) -> None:
    if use_fallback:
        monkeypatch.setattr(config, "dotenv_values", None)

    for key in (
        "SITAKA_TEST_SHELL",
        "SITAKA_TEST_EMPTY_SHADOW",
        "SITAKA_TEST_PH_SHADOW",
        "SITAKA_TEST_CWD_WINS",
        "SITAKA_TEST_ONLY_EMPTY",
    ):
        monkeypatch.delenv(key, raising=False)

    monkeypatch.setenv("SITAKA_TEST_SHELL", "from_shell")

    cwd_dir = tmp_path / "cwd"
    cwd_dir.mkdir()
    (cwd_dir / ".env").write_text(
        "\n".join(
            [
                "\ufeffSITAKA_TEST_SHELL=from_cwd",
                "SITAKA_TEST_EMPTY_SHADOW=",
                "SITAKA_TEST_PH_SHADOW=your_email@example.com",
                "SITAKA_TEST_CWD_WINS=cwd_real_key",
                "SITAKA_TEST_ONLY_EMPTY=",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    home_dir = tmp_path / "home"
    home_env = home_dir / ".config" / "sitaka-research" / ".env"
    home_env.parent.mkdir(parents=True)
    home_env.write_text(
        "\n".join(
            [
                "SITAKA_TEST_EMPTY_SHADOW=home_real_key",
                "SITAKA_TEST_PH_SHADOW=researcher@univ.edu",
                "SITAKA_TEST_CWD_WINS=home_fallback_key",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    monkeypatch.chdir(cwd_dir)
    monkeypatch.setattr(Path, "home", lambda: home_dir)

    loaded = load_env(override=False)
    assert loaded == cwd_dir / ".env"
    assert os.environ["SITAKA_TEST_SHELL"] == "from_shell"
    assert os.environ["SITAKA_TEST_EMPTY_SHADOW"] == "home_real_key"
    assert os.environ["SITAKA_TEST_PH_SHADOW"] == "researcher@univ.edu"
    assert os.environ["SITAKA_TEST_CWD_WINS"] == "cwd_real_key"
    assert os.environ["SITAKA_TEST_ONLY_EMPTY"] == ""


@pytest.mark.parametrize("use_fallback", [False, True])
def test_load_env_override_respects_explicit_clear(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, use_fallback: bool
) -> None:
    if use_fallback:
        monkeypatch.setattr(config, "dotenv_values", None)

    monkeypatch.setenv("SITAKA_TEST_CLEAR", "old_active_key")

    home_dir = tmp_path / "home"
    home_env = home_dir / ".config" / "sitaka-research" / ".env"
    home_env.parent.mkdir(parents=True)
    home_env.write_text("SITAKA_TEST_CLEAR=home_key\n", encoding="utf-8")

    explicit_env = tmp_path / "explicit.env"
    explicit_env.write_text("SITAKA_TEST_CLEAR=\n", encoding="utf-8")

    empty_cwd = tmp_path / "empty_cwd"
    empty_cwd.mkdir()
    monkeypatch.chdir(empty_cwd)
    monkeypatch.setattr(Path, "home", lambda: home_dir)

    load_env(explicit_env, override=True)
    assert os.environ["SITAKA_TEST_CLEAR"] == ""


def test_is_valid_env_value_expanded_placeholders() -> None:
    invalid_values = [
        None,
        "",
        "   ",
        "xxx",
        "XXXX",
        "your_api_key_here",
        "your-api-key",
        "replace_me",
        "changeme",
        "user@example.com",
        "user@example.org",
        "user@example.net",
        "<your-key>",
        "<API_KEY>",
        "<>",
        "todo",
        "TBD",
        "Placeholder",
    ]
    for val in invalid_values:
        assert not is_valid_env_value(val), f"Expected placeholder to be rejected: {val!r}"

    valid_values = [
        "sk_live_abcxxx123",
        "todo_real_token_99",
        "my-key#1",
        "researcher@univ.edu",
        "placeholder_real_999",
    ]
    for val in valid_values:
        assert is_valid_env_value(val), f"Expected real value to be accepted: {val!r}"


def test_branch_mode_helpers_normalize_and_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SITAKA_TIER_MODE", "FREE")
    monkeypatch.setenv("CROSSREF_MODE", "Plus")
    monkeypatch.setenv("SEMANTIC_SCHOLAR_MODE", "invalid_mode")
    monkeypatch.setenv("SPRINGER_API_MODE", "OPENACCESS")
    monkeypatch.setenv("CORE_API_ENDPOINT", "bogus")
    monkeypatch.setenv("WOS_API_MODE", "Starter")

    assert get_tier_mode() == "free"
    assert get_tier_mode("full") == "full"
    assert get_tier_mode("unknown") == "balanced"
    assert get_mode("CROSSREF_MODE") == "plus"
    assert get_mode("SEMANTIC_SCHOLAR_MODE") == "auto"
    assert get_mode("SPRINGER_API_MODE") == "openaccess"
    assert get_mode("CORE_API_ENDPOINT") == "works"
    assert get_mode("WOS_API_MODE") == "starter"
    assert get_env_choice("WOS_API_MODE", ("expanded", "starter"), "expanded", override="EXPANDED") == "expanded"

    modes = get_branch_modes()
    assert set(modes.keys()) == set(BRANCH_MODE_OPTIONS.keys())
    assert modes == {
        "SITAKA_TIER_MODE": "free",
        "CROSSREF_MODE": "plus",
        "SEMANTIC_SCHOLAR_MODE": "auto",
        "SPRINGER_API_MODE": "openaccess",
        "CORE_API_ENDPOINT": "works",
        "WOS_API_MODE": "starter",
    }

    with pytest.raises(KeyError, match="Unknown branch mode"):
        get_mode("NOT_A_MODE")


def test_provider_catalog_invariants_and_immutability() -> None:
    assert len(PROVIDER_SPECS) == 25
    assert len(PROVIDER_SPECS_BY_ID) == 25

    tier_counts = {"free": 0, "free_key": 0, "commercial": 0}
    repo_root = Path(__file__).resolve().parents[1]
    for spec in PROVIDER_SPECS:
        tier_counts[spec.tier] += 1
        assert spec.base_url.startswith("https://"), f"{spec.id} base_url must use https://"
        assert spec.signup_url.startswith("https://"), f"{spec.id} signup_url must use https://"
        if spec.mcp_template:
            tpl_path = repo_root / spec.mcp_template
            assert tpl_path.is_file(), f"{spec.id} references missing mcp_template: {spec.mcp_template}"

    assert tier_counts == {"free": 18, "free_key": 3, "commercial": 4}

    with pytest.raises(TypeError):
        PROVIDER_SPECS_BY_ID["fake"] = PROVIDER_SPECS[0]  # type: ignore[index]

    dup = ProviderSpec(id="dup", name="Dup", tier="free", base_url="https://example.edu")
    with pytest.raises(ValueError, match="Duplicate ProviderSpec.id"):
        _build_provider_index((dup, dup))
