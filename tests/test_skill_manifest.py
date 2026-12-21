"""Tests for Sitaka SKILL.md and 12 Sitaka command skills (25 providers + 10 MCPs + Modes A-K)."""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL_PATH = REPO_ROOT / "SKILL.md"
TOP_LEVEL_SITAKA_SKILLS = (
    "sitaka",
    "sitaka-research",
    "sitaka-cite",
    "sitaka-doi",
    "sitaka-gap",
    "sitaka-write",
    "sitaka-polish",
    "sitaka-publish",
    "sitaka-word",
    "sitaka-audit",
    "sitaka-extract",
    "sitaka-mendeley",
)
GSD_SKILLS = (
    "codebase-mapper",
    "context-compressor",
    "context-fetch",
    "context-health-monitor",
    "debugger",
    "empirical-validation",
    "executor",
    "plan-checker",
    "planner",
    "subagent-delegation",
    "token-budget",
    "verifier",
)
ALL_25_PROVIDERS = (
    "OpenAlex",
    "Crossref",
    "arXiv",
    "Unpaywall",
    "Europe PMC",
    "DOAJ",
    "DBLP",
    "OpenAIRE",
    "ERIC",
    "HAL",
    "Zenodo",
    "bioRxiv",
    "PubMed",
    "Semantic Scholar",
    "CORE",
    "NASA ADS",
    "Scopus",
    "Springer Nature",
    "IEEE Xplore",
    "Google Scholar",
    "Web of Science",
    "DataCite",
    "PLOS",
    "PMC",
    "OpenCitations",
)
ALL_10_MCPS = (
    "sitaka-mcp",
    "pubmed-mcp",
    "arxiv-mcp-server",
    "paper-search-mcp",
    "serpapi-mcp",
    "openalex-mcp",
    "hal-mcp",
    "scix-mcp",
    "shamela-mcp",
    "mendeley-mcp",
)
FORBIDDEN_HOST_PATH_PATTERNS = (
    r"[A-Za-z]:\\Users\\",
    r"[A-Za-z]:[/\\]My Drive\b",
    r"/Users/[A-Za-z0-9._-]+/",
    r"/home/[A-Za-z0-9._-]+/",
)
FORBIDDEN_PERSONAL_DATA_PATTERNS = (
    r"[A-Za-z0-9._%+-]+@(?:gmail|yahoo|hotmail|outlook|icloud)\.com\b",
)


def _read_text(path: Path) -> str:
    assert path.is_file(), f"Missing {path}"
    return path.read_text(encoding="utf-8")


def _extract_frontmatter(text: str, label: str) -> str:
    match = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n", text, flags=re.DOTALL)
    assert match is not None, f"{label} must start with YAML frontmatter"
    return match.group(1)


def test_skill_frontmatter_and_line_budget() -> None:
    text = _read_text(SKILL_PATH)
    lines = text.splitlines()
    assert len(lines) <= 180, f"SKILL.md too long for progressive disclosure ({len(lines)} lines)"

    frontmatter = _extract_frontmatter(text, "SKILL.md")
    assert "name: sitaka-academic-research-suite" in frontmatter
    assert "description:" in frontmatter


def test_skill_relative_links_exist() -> None:
    text = _read_text(SKILL_PATH)
    links = re.findall(r"\[[^\]]+\]\(([^)]+)\)", text)
    assert links, "SKILL.md should link to bundled workflows, skills, agents, and docs"
    for target in links:
        if target.startswith(("http://", "https://", "mailto:", "#")):
            continue
        clean_target = target.split("#", 1)[0]
        resolved = REPO_ROOT / clean_target
        assert resolved.exists(), f"Broken relative link in SKILL.md: {target}"


def test_root_and_router_cover_all_25_providers_supp_ai_and_10_mcps() -> None:
    for rel_path in ("SKILL.md", "skills/sitaka/SKILL.md"):
        text = _read_text(REPO_ROOT / rel_path)
        assert "SUPP.AI" in text, f"{rel_path} missing SUPP.AI coverage"
        assert "Shamela" in text, f"{rel_path} missing Shamela coverage"
        for provider in ALL_25_PROVIDERS:
            assert provider in text, f"{rel_path} missing provider: {provider}"
        for mcp_name in ALL_10_MCPS:
            assert mcp_name in text, f"{rel_path} missing MCP server: {mcp_name}"
    shamela_tpl = REPO_ROOT / "mcp" / "shamela-mcp.json"
    assert shamela_tpl.is_file()
    assert "https://mcp.shamela.ws" in shamela_tpl.read_text(encoding="utf-8")


def test_skill_methodology_sections_present() -> None:
    text = _read_text(SKILL_PATH)
    required_markers = [
        "/sitaka",
        "/sitaka-research",
        "/sitaka-cite",
        "/sitaka-doi",
        "/sitaka-gap",
        "/sitaka-write",
        "/sitaka-polish",
        "/sitaka-publish",
        "/sitaka-word",
        "/sitaka-audit",
        "/sitaka-extract",
        "/sitaka-mendeley",
        "Master Literature Research",
        "Draft Citation Assistant",
        "DOI Verification",
        "Academic Revision & Gap Analysis",
        "Academic Drafting & Research Design",
        "Bilingual Prose Polish & Anti-AI-Slop",
        "Journal Publishing & Peer-Review",
        "Compilation & Lossless DOCX Export",
        "Bibliography Audit & Claim Fact-Check",
        "Full-Text & Dataset Extraction",
        "Mendeley & CSL Citations",
        "Gate 1 — Domain Gate",
        "Gate 4 — Evidence Gate",
        "Page Verification Tiering",
        "Epistemological Gap",
        "Ontological Gap",
        "Axiological Gap",
        "Planning Lock",
        "Empirical Validation",
    ]
    for marker in required_markers:
        assert marker in text, f"Missing expected Sitaka methodology section/marker: {marker}"


def test_twelve_sitaka_command_skills_structure_links_and_portability() -> None:
    for skill_name in TOP_LEVEL_SITAKA_SKILLS:
        skill_dir = REPO_ROOT / "skills" / skill_name
        skill_file = skill_dir / "SKILL.md"
        text = _read_text(skill_file)
        lines = text.splitlines()
        assert len(lines) <= 120, f"skills/{skill_name}/SKILL.md exceeds 120-line budget ({len(lines)} lines)"

        frontmatter = _extract_frontmatter(text, f"skills/{skill_name}/SKILL.md")
        assert f"name: {skill_name}" in frontmatter
        desc_match = re.search(r"^description:\s*(.+)", frontmatter, flags=re.MULTILINE)
        assert desc_match is not None and desc_match.group(1).strip(), (
            f"skills/{skill_name}/SKILL.md must have a non-empty description"
        )

        links = re.findall(r"\[[^\]]+\]\(([^)]+)\)", text)
        for target in links:
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            clean_target = target.split("#", 1)[0]
            resolved = (skill_dir / clean_target).resolve()
            assert resolved.exists(), f"Broken relative link in skills/{skill_name}/SKILL.md: {target}"
            assert resolved.is_relative_to(skill_dir.resolve()), (
                f"Relative link {target!r} in skills/{skill_name}/SKILL.md escapes skill directory"
            )


def test_sitaka_brand_hygiene_and_zero_leaks() -> None:
    files_to_scan = [
        SKILL_PATH,
        REPO_ROOT / "README.md",
        REPO_ROOT / "install.ps1",
        REPO_ROOT / "install.sh",
    ]
    for skill_name in TOP_LEVEL_SITAKA_SKILLS:
        skill_dir = REPO_ROOT / "skills" / skill_name
        for file_path in sorted(skill_dir.rglob("*")):
            if file_path.is_file() and "__pycache__" not in file_path.parts:
                files_to_scan.append(file_path)

    for file_path in files_to_scan:
        rel = file_path.relative_to(REPO_ROOT)
        text = _read_text(file_path)
        for pattern in FORBIDDEN_HOST_PATH_PATTERNS:
            match = re.search(pattern, text, flags=re.IGNORECASE)
            assert match is None, f"{rel} leaked local host path matching {pattern!r}: {match.group(0)!r}"
        for pattern in FORBIDDEN_PERSONAL_DATA_PATTERNS:
            match = re.search(pattern, text, flags=re.IGNORECASE)
            assert match is None, f"{rel} leaked personal data matching {pattern!r}: {match.group(0)!r}"


def test_third_party_notices_present() -> None:
    notices = _read_text(REPO_ROOT / "THIRD_PARTY_NOTICES.md")
    assert "MIT License" in notices
    assert "Apache License 2.0" in notices
    assert "sitaka-polish" in notices
    assert "sitaka-audit" in notices
    assert "sitaka-extract" in notices
    assert "sitaka-mendeley" in notices


def test_installers_sync_all_twelve_sitaka_command_skills() -> None:
    from sitaka_research import setup_core

    assert sorted(setup_core.TOP_LEVEL_SKILLS) == sorted(TOP_LEVEL_SITAKA_SKILLS)
    for skill_name in TOP_LEVEL_SITAKA_SKILLS:
        assert (REPO_ROOT / "skills" / skill_name / "SKILL.md").is_file()


def test_skills_dir_contains_only_twelve_sitaka_skills() -> None:
    actual_dirs = sorted(p.name for p in (REPO_ROOT / "skills").iterdir() if p.is_dir())
    assert actual_dirs == sorted(TOP_LEVEL_SITAKA_SKILLS), (
        f"skills/ must contain only the 12 Sitaka command skills; found {actual_dirs}"
    )


def test_gsd_directory_layout_and_internal_references() -> None:
    assert not (REPO_ROOT / "workflows").exists(), "Legacy top-level workflows/ directory must be moved to gsd/workflows/"
    assert not (REPO_ROOT / "agents").exists(), "Legacy top-level agents/ directory must be moved to gsd/agents/"

    gsd_root = REPO_ROOT / "gsd"
    assert (gsd_root / "README.md").is_file(), "Missing gsd/README.md index"
    assert sorted(p.name for p in (gsd_root / "skills").iterdir() if p.is_dir()) == sorted(GSD_SKILLS)
    for skill_name in GSD_SKILLS:
        skill_text = _read_text(gsd_root / "skills" / skill_name / "SKILL.md")
        fm = _extract_frontmatter(skill_text, f"gsd/skills/{skill_name}/SKILL.md")
        assert f"name: {skill_name}" in fm
        assert "description:" in fm

    workflows = list((gsd_root / "workflows").glob("*.md"))
    agents = list((gsd_root / "agents").glob("gsd-*.md"))
    assert len(workflows) == 27, f"Expected 27 GSD workflows, found {len(workflows)}"
    assert len(agents) == 5, f"Expected 5 GSD agents, found {len(agents)}"

    for wf_path in workflows:
        fm = _extract_frontmatter(_read_text(wf_path), f"gsd/workflows/{wf_path.name}")
        assert "description:" in fm

    for agent_path in agents:
        fm = _extract_frontmatter(_read_text(agent_path), f"gsd/agents/{agent_path.name}")
        assert f"name: {agent_path.stem}" in fm
        assert "description:" in fm
        assert "gsd/skills/" in fm

    stale_markers = (
        ".agents/skills/",
        ".agents/agents/",
        ".gsd-install-temp",
        ".gsd-update-temp",
        "toonight/get-shit-done-for-antigravity",
    )
    for md_path in sorted([*workflows, *agents, *(gsd_root / "skills").rglob("*.md")]):
        text = _read_text(md_path)
        rel = md_path.relative_to(REPO_ROOT)
        for marker in stale_markers:
            assert marker not in text, f"Stale upstream ref {marker!r} in {rel}"
        for gsd_ref in re.findall(r"gsd/(?:skills|workflows|agents)/[A-Za-z0-9_.-]+(?:/SKILL\.md)?", text):
            assert (REPO_ROOT / gsd_ref).exists(), f"Broken GSD ref {gsd_ref!r} in {rel}"


def test_skills_hand_off_instead_of_calling_each_others_scripts() -> None:
    """Zero overlap: a skill's Markdown names only its own scripts and stays inside its own directory."""
    scripts = {
        name: {p.name for p in (REPO_ROOT / "skills" / name / "scripts").rglob("*.py")} - {"__init__.py"}
        for name in TOP_LEVEL_SITAKA_SKILLS
    }
    for name in TOP_LEVEL_SITAKA_SKILLS[1:]:  # the router lists what each mode produces
        foreign = {f: other for other, files in scripts.items() if other != name for f in files - scripts[name]}
        for path in (REPO_ROOT / "skills" / name).rglob("*.md"):
            text = _read_text(path)
            hits = sorted(f"{f} ({other})" for f, other in foreign.items() if re.search(rf"(?<![\w-]){re.escape(f)}\b", text))
            assert not hits, f"{path.relative_to(REPO_ROOT)} calls scripts owned by another skill: {hits}"
            paths = [o for o in TOP_LEVEL_SITAKA_SKILLS if o != name and re.search(rf"(?<!/){re.escape(o)}/(scripts|references)\b", text)]
            assert not paths, f"{path.relative_to(REPO_ROOT)} reaches into: {paths}"


def test_other_citation_styles_route_only_to_mendeley() -> None:
    for name in ("sitaka-cite", "sitaka-publish", "sitaka-write", "sitaka-research", "sitaka-doi", "sitaka-word", "sitaka"):
        assert "/sitaka-mendeley" in _read_text(REPO_ROOT / "skills" / name / "SKILL.md"), name
