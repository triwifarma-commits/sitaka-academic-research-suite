from __future__ import annotations

import re
from pathlib import Path

from sitaka_research import __version__
from sitaka_research.config import OS_ENV_ONLY_VARS, PROVIDER_SPECS
from sitaka_research.mcp_server import _PROVIDER_DOC_ALIASES

REPO_ROOT = Path(__file__).resolve().parents[1]
DOCS_DIR = REPO_ROOT / "docs"
PROVIDER_DOCS_DIR = DOCS_DIR / "providers"


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_provider_docs_parity_with_specs() -> None:
    expected_stems = {_PROVIDER_DOC_ALIASES.get(spec.id, spec.id) for spec in PROVIDER_SPECS}
    actual_stems = {p.stem for p in PROVIDER_DOCS_DIR.glob("*.md")}

    assert len(PROVIDER_SPECS) == 25
    assert actual_stems == expected_stems, (
        f"docs/providers/ mismatch: missing={sorted(expected_stems - actual_stems)}, "
        f"extra={sorted(actual_stems - expected_stems)}"
    )

    for spec in PROVIDER_SPECS:
        stem = _PROVIDER_DOC_ALIASES.get(spec.id, spec.id)
        doc_path = PROVIDER_DOCS_DIR / f"{stem}.md"
        text = _read_text(doc_path)

        for env_var in spec.env_vars:
            assert env_var in text, f"{doc_path.name} missing env var {env_var}"
        if spec.mcp_template:
            assert spec.mcp_template in text, f"{doc_path.name} missing MCP template {spec.mcp_template}"
        if spec.base_url:
            assert spec.base_url.rstrip("/") in text, f"{doc_path.name} missing base URL {spec.base_url}"


def test_all_mcp_templates_documented_in_providers_and_api_keys_guide() -> None:
    mcp_templates = sorted(p.name for p in (REPO_ROOT / "mcp").glob("*.json"))
    assert len(mcp_templates) == 10, f"Expected 10 MCP templates, found {len(mcp_templates)}: {mcp_templates}"

    providers_doc = _read_text(DOCS_DIR / "PROVIDERS.md")
    api_keys_doc = _read_text(DOCS_DIR / "API_KEYS_GUIDE.md")

    for template_name in mcp_templates:
        assert template_name in providers_doc, f"docs/PROVIDERS.md missing {template_name}"
        assert template_name in api_keys_doc, f"docs/API_KEYS_GUIDE.md missing {template_name}"


def test_all_env_example_vars_documented_in_api_keys_guide() -> None:
    env_example = _read_text(REPO_ROOT / ".env.example")
    env_vars = sorted(set(re.findall(r"^#?\s*([A-Z][A-Z0-9_]+)=", env_example, re.MULTILINE)))
    api_keys_doc = _read_text(DOCS_DIR / "API_KEYS_GUIDE.md")

    missing = [var for var in env_vars if var not in api_keys_doc]
    assert not missing, f"docs/API_KEYS_GUIDE.md missing .env.example vars: {missing}"


def test_docs_relative_markdown_links_resolve() -> None:
    files_to_check = [
        *sorted(REPO_ROOT.glob("*.md")),
        *sorted(DOCS_DIR.rglob("*.md")),
        *sorted((REPO_ROOT / "mcp").rglob("*.md")),
        *sorted((REPO_ROOT / "skills").rglob("*.md")),
    ]
    link_re = re.compile(r"\[[^\]]+\]\(([^)]+)\)")

    for md_path in files_to_check:
        text = _read_text(md_path)
        for match in link_re.finditer(text):
            target = match.group(1).split("#", 1)[0].strip()
            if not target or target.startswith(("http://", "https://", "mailto:", "ui://", "sitaka://", "sidecar://")):
                continue
            resolved = (md_path.parent / target).resolve()
            assert resolved.exists(), f"Broken relative link in {md_path.relative_to(REPO_ROOT)}: {target}"


def test_third_party_notices_and_architecture_sync() -> None:
    notices = _read_text(REPO_ROOT / "THIRD_PARTY_NOTICES.md")
    for required in (
        "blader/humanizer",
        "adhiprib/humanizer-indonesia",
        "onesoira/humanizer-bahasa-indonesia",
        "@modelcontextprotocol/ext-apps",
        "@modelcontextprotocol/sdk",
        "**zod**",
        "zod-to-json-schema",
        "ISC License Text",
        "src/sitaka_research/ui/setup_wizard.html",
        "Apache License 2.0",
        "skills/sitaka-audit/",
        "skills/sitaka-extract/",
        "SUPP.AI",
        "CC BY-NC 4.0",
        "Maktabah al-Shamela",
        "pallaprolus/mendeley-mcp",
        "skills/sitaka-mendeley/",
    ):
        assert required in notices, f"THIRD_PARTY_NOTICES.md missing {required!r}"

    arch = _read_text(DOCS_DIR / "ARCHITECTURE.md")
    for required in (
        "```mermaid",
        "setup_core.py",
        "mcp_prompts.py",
        "ui://sitaka/setup-wizard.html",
        "mcp/antigravity-plugin/",
        "11 model-visible tools",
        "8 app-only Setup Wizard tools",
        "12 Sitaka command skills",
        "12-skill + GSD",
        "11 workflow prompts",
        "update_check.py",
        "mendeley-mcp",
    ):
        assert required in arch, f"docs/ARCHITECTURE.md missing {required!r}"

    mcp_readme = _read_text(REPO_ROOT / "mcp" / "README.md")
    for required in (
        "11 prompts + completions + logging",
        "10 Model-Visible + 8 App-Only Setup Wizard Tools",
        "### Prompts (11 — Sitaka Modes A–K)",
        "`sitaka_word`",
        "`sitaka_mendeley`",
    ):
        assert required in mcp_readme, f"mcp/README.md missing {required!r}"

    skills_guide = _read_text(DOCS_DIR / "SKILLS_GUIDE.md")
    for required in (
        "11 non-overlapping academic modes (A–K)",
        "## 3. Mode-by-Mode Guide (A–K)",
        "### Mode K (`/sitaka-mendeley`)",
    ):
        assert required in skills_guide, f"docs/SKILLS_GUIDE.md missing {required!r}"


def test_runtime_env_vars_outside_env_example_are_documented() -> None:
    docs = _read_text(DOCS_DIR / "API_KEYS_GUIDE.md") + _read_text(REPO_ROOT / "mcp" / "README.md")
    missing = sorted(v for v in {*OS_ENV_ONLY_VARS, "SITAKA_NO_UPDATE_CHECK", "SITAKA_DISABLE_MCP_PROMPTS"} if v not in docs)
    assert not missing, f"Undocumented runtime env vars: {missing}"


def test_release_version_and_mode_count_synced() -> None:
    readme = _read_text(REPO_ROOT / "README.md")
    assert f"release-v{__version__}-" in readme
    assert f"version = {{{__version__}}}" in readme
    install_refs = re.findall(r"sitaka-academic-research-suite/(?:archive/refs/tags/)?v(\d+\.\d+\.\d+)", readme)
    assert install_refs and set(install_refs) == {__version__}

    minor_series = ".".join(__version__.split(".")[:2]) + ".x"
    assert re.search(rf"\| `{re.escape(minor_series)}` \| Yes", _read_text(REPO_ROOT / "SECURITY.md"))

    for banner in ("banner-dark.svg", "banner-light.svg"):
        text = _read_text(DOCS_DIR / "assets" / banner)
        for label in ("25 Scholarly Databases", "11 Research Modes", "10 MCP Servers"):
            assert label in text, f"{banner} missing {label!r}"


def test_current_docs_have_no_stale_labels() -> None:
    """CHANGELOG.md keeps its history and is not scanned."""
    stale = re.compile(
        r"sitaka-export|\b10 (?:Core Academic|end-to-end)|\bA[–-]J\b|\b11[ -](?:Sitaka |command )?skills?\b"
        r"|\b9 (?:verified )?MCP|Companion skill|\b10 (?:workflow )?prompts|\bsetup_wizard\.py",
        re.IGNORECASE,
    )
    paths = [
        REPO_ROOT / "README.md",
        REPO_ROOT / "SKILL.md",
        *DOCS_DIR.rglob("*.md"),
        *(REPO_ROOT / "mcp").rglob("*.md"),
        *(REPO_ROOT / "skills").rglob("*.md"),
    ]
    hits = [f"{p.relative_to(REPO_ROOT)}: {m.group(0)}" for p in paths for m in stale.finditer(_read_text(p))]
    assert not hits, f"Stale labels: {hits}"
