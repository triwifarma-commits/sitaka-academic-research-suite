"""Zero-dependency MCP 2025-06-18 prompt templates and argument completions for Sitaka."""

from __future__ import annotations

from typing import Any, Optional

from .citations import VALID_CITATION_STYLES
from .config import PROVIDER_SPECS_BY_ID

MAX_COMPLETION_VALUES = 100

_SITAKA_INVARIANTS = (
    "Sitaka Non-Negotiable Invariants:\n"
    "1. Zero Hallucination: Never fabricate DOIs, PMIDs, authors, years, venues, journal metrics, "
    "abstracts, or page numbers; flag RETRACTED, BLOCKED, and [NEEDS_LITERATURE: ...] transparently.\n"
    "2. Planning Lock: Clarify scope and deliverables before running broad searches or multi-file edits.\n"
    "3. Empirical Validation: Ground every bibliographic claim in tool output from sitaka-mcp "
    "(search_papers, verify_doi, resolve_identifier, format_citations, supp_ai_lookup, journal_rank_lookup, shamela_search, shamela_open)."
)

PROMPT_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "sitaka_research",
        "title": "Mode A — Master Literature Research",
        "description": (
            "Run a structured multi-provider academic literature survey with thematic clustering, "
            "4-gate evidence screening, and zero-hallucination consensus synthesis."
        ),
        "arguments": [
            {"name": "topic", "description": "Research topic, question, or search scope.", "required": True},
            {"name": "tier", "description": "Optional provider tier override ('free', 'balanced', or 'full').", "required": False},
            {"name": "year_from", "description": "Optional inclusive minimum publication year (e.g. '2020').", "required": False},
            {"name": "language", "description": "Output language ('en', 'id', or 'bilingual').", "required": False},
            {"name": "providers", "description": "Optional comma-separated provider IDs (e.g. 'openalex,arxiv,pubmed').", "required": False},
        ],
    },
    {
        "name": "sitaka_cite",
        "title": "Mode B — Draft Citation Assistant",
        "description": (
            "Ground a draft paragraph or claim with verified scholarly citations, claim-level relevance "
            "scoring, and paste-ready academic prose."
        ),
        "arguments": [
            {"name": "draft", "description": "Draft paragraph or claim needing grounded citations.", "required": True},
            {"name": "citation_style", "description": "Citation style ('apa7', 'chicago17', 'bibtex', or 'ris').", "required": False},
            {"name": "language", "description": "Output language ('en', 'id', or 'bilingual').", "required": False},
        ],
    },
    {
        "name": "sitaka_doi",
        "title": "Mode C — DOI Verification & Integrity Card",
        "description": (
            "Verify a DOI or DOI URL across authoritative registries, detect retractions or metadata "
            "mismatches, confirm OA PDF availability, and generate verified citations."
        ),
        "arguments": [
            {"name": "doi", "description": "DOI string or URL to verify.", "required": True},
            {"name": "expected_title", "description": "Optional expected title for mismatch detection.", "required": False},
            {"name": "expected_author", "description": "Optional expected author/surname for mismatch detection.", "required": False},
            {"name": "expected_year", "description": "Optional expected publication year for mismatch detection.", "required": False},
        ],
    },
    {
        "name": "sitaka_gap",
        "title": "Mode D — Research Gap Analysis & Deep Revision",
        "description": (
            "Map Epistemological, Ontological, and Axiological research gaps from a literature set, "
            "or run a structured 9-dimension substantive academic revision audit."
        ),
        "arguments": [
            {"name": "focus", "description": "Topic, literature matrix, or manuscript excerpt to analyze.", "required": True},
            {"name": "mode", "description": "Analysis mode ('gap_map' or 'revision_audit').", "required": False},
        ],
    },
    {
        "name": "sitaka_write",
        "title": "Mode E — Academic Drafting & Research Design",
        "description": (
            "Transform verified Sitaka literature matrices into source-grounded IMRaD manuscripts, "
            "justified research designs, comparative studies, or reflective essays."
        ),
        "arguments": [
            {"name": "topic", "description": "Manuscript title, section goal, or research design brief.", "required": True},
            {"name": "format", "description": "Document format ('imrad', 'research_design', 'comparative', 'reflective_essay').", "required": False},
            {"name": "citation_style", "description": "Citation style ('apa7' or 'chicago17').", "required": False},
            {"name": "language", "description": "Drafting language ('en' or 'id').", "required": False},
        ],
    },
    {
        "name": "sitaka_polish",
        "title": "Mode F — Bilingual Prose Polish & Anti-AI-Slop Audit",
        "description": (
            "Edit and audit English or Indonesian academic prose to eliminate AI-isms, calques, and "
            "stiff phrasing while preserving all facts, citations, and author voice."
        ),
        "arguments": [
            {"name": "text", "description": "Prose passage or section to polish and audit.", "required": True},
            {"name": "language", "description": "Prose language ('en', 'id', or 'bilingual').", "required": False},
            {"name": "strictness", "description": "Edit strictness ('light', 'standard', or 'strict').", "required": False},
        ],
    },
    {
        "name": "sitaka_publish",
        "title": "Mode G — Journal Targeting, Peer-Review & Rebuttal",
        "description": (
            "Manage the post-draft-to-accepted journal lifecycle across national (SINTA/OJS) and "
            "international (Scopus/WoS) venues: targeting, mock review, blinding, and rebuttal matrices."
        ),
        "arguments": [
            {"name": "manuscript_summary", "description": "Abstract, target scope, or reviewer comments.", "required": True},
            {"name": "venue_tier", "description": "Target venue tier ('sinta', 'scopus', 'wos', or 'mixed').", "required": False},
            {"name": "stage", "description": "Publishing stage ('targeting', 'mock_review', 'submission_pack', or 'rebuttal').", "required": False},
        ],
    },
    {
        "name": "sitaka_word",
        "title": "Mode H — Manuscript Compilation & Lossless DOCX Export",
        "description": (
            "Compile multi-chapter Markdown drafts into one unified manuscript with deduplicated APA 7th "
            "references (0 orphan entries) and export losslessly to 1-column A4 journal Word (.docx)."
        ),
        "arguments": [
            {"name": "source_path", "description": "Path to Markdown chapter directory or unified manuscript.", "required": True},
            {"name": "citation_style", "description": "Reference deduplication style ('apa7').", "required": False},
            {"name": "paper_size", "description": "Target page size ('a4' or 'letter').", "required": False},
        ],
    },
    {
        "name": "sitaka_audit",
        "title": "Mode I — Bibliography Audit & Claim Fact-Checking",
        "description": (
            "Audit academic manuscripts or standalone reference lists by verifying reference metadata "
            "via CrossRef/OpenAlex and fact-checking attributed claims against full-text PDFs."
        ),
        "arguments": [
            {"name": "source_path", "description": "Path to manuscript (.pdf/.md) or reference list to audit.", "required": True},
            {"name": "audit_scope", "description": "Audit depth ('full_manuscript', 'references_only', or 'claims_and_pdfs').", "required": False},
        ],
    },
    {
        "name": "sitaka_extract",
        "title": "Mode J — Full-Text Acquisition, PDF Decomposition & Dataset Curation",
        "description": (
            "Download academic papers and supplements, decompose PDFs and tables with bounding-box "
            "provenance, and curate provenance-verified structured datasets (JSON/CSV/XLSX)."
        ),
        "arguments": [
            {"name": "target", "description": "Paper IDs/DOIs, local paper directory, or extraction brief.", "required": True},
            {"name": "stage", "description": "Pipeline stage ('download', 'decompose', 'curate', or 'end_to_end').", "required": False},
            {"name": "output_format", "description": "Dataset output format ('json', 'csv', or 'xlsx').", "required": False},
        ],
    },
    {
        "name": "sitaka_mendeley",
        "title": "Mode K — Mendeley Library & CSL Citations",
        "description": (
            "Manage a personal Mendeley library via mendeley-mcp and render CSL citations from "
            "[@key] markers (.bib, .ris, or CSL-JSON) with footnotes, in-text citations, and optional Cite-O-Matic fields."
        ),
        "arguments": [
            {"name": "source_path", "description": "Path to Markdown draft with [@key] markers or Mendeley folder/query.", "required": True},
            {"name": "style", "description": "CSL style filename (e.g. 'apa-7th.csl', 'chicago-note-en.csl', 'ieee.csl').", "required": False},
            {"name": "word_field", "description": "Word field mode ('none' or 'csl' for Mendeley Desktop Cite-O-Matic).", "required": False},
        ],
    },
]

_PROMPTS_BY_NAME: dict[str, dict[str, Any]] = {p["name"]: p for p in PROMPT_DEFINITIONS}
_PROMPT_ALIASES: dict[str, str] = {"sitaka_export": "sitaka_word"}

_PROMPT_COMPLETIONS: dict[str, dict[str, tuple[str, ...]]] = {
    "sitaka_research": {
        "tier": ("free", "balanced", "full"),
        "language": ("en", "id", "bilingual"),
    },
    "sitaka_cite": {
        "citation_style": tuple(VALID_CITATION_STYLES),
        "language": ("en", "id", "bilingual"),
    },
    "sitaka_gap": {
        "mode": ("gap_map", "revision_audit"),
    },
    "sitaka_write": {
        "format": ("imrad", "research_design", "comparative", "reflective_essay"),
        "citation_style": ("apa7", "chicago17"),
        "language": ("en", "id"),
    },
    "sitaka_polish": {
        "language": ("en", "id", "bilingual"),
        "strictness": ("light", "standard", "strict"),
    },
    "sitaka_publish": {
        "venue_tier": ("sinta", "scopus", "wos", "mixed"),
        "stage": ("targeting", "mock_review", "submission_pack", "rebuttal"),
    },
    "sitaka_word": {
        "citation_style": ("apa7",),
        "paper_size": ("a4", "letter"),
    },
    "sitaka_audit": {
        "audit_scope": ("full_manuscript", "references_only", "claims_and_pdfs"),
    },
    "sitaka_extract": {
        "stage": ("download", "decompose", "curate", "end_to_end"),
        "output_format": ("json", "csv", "xlsx"),
    },
    "sitaka_mendeley": {
        "style": (
            "apa-7th.csl",
            "campus-id-classic.csl",
            "chicago-note-en.csl",
            "chicago-note-id.csl",
            "ieee.csl",
            "iso-690-numeric-safe.csl",
            "mla-9th.csl",
            "turabian-note-en.csl",
        ),
        "word_field": ("none", "csl"),
    },
}


def _clean_arg(arguments: dict[str, Any], key: str, default: str = "") -> str:
    raw = arguments.get(key)
    if raw is None:
        return default
    return str(raw).strip() or default


def _render_prompt_body(name: str, args: dict[str, Any]) -> str:
    if name == "sitaka_research":
        topic = _clean_arg(args, "topic")
        tier = _clean_arg(args, "tier", "balanced")
        year_from = _clean_arg(args, "year_from")
        language = _clean_arg(args, "language", "en")
        providers = _clean_arg(args, "providers")
        filters = [f"tier={tier}", f"language={language}"]
        if year_from:
            filters.append(f"year_from={year_from}")
        if providers:
            filters.append(f"providers={providers}")
        return (
            f"Execute Sitaka Mode A (Master Literature Research) on: {topic}\n"
            f"Parameters: {', '.join(filters)}\n\n"
            "Workflow:\n"
            "1. Call `search_papers` via sitaka-mcp across relevant academic providers (and `supp_ai_lookup` "
            "or `shamela_search` if biomedical interactions or classical Arabic/Islamic texts apply).\n"
            "2. Screen candidates through 4-gate evidence screening (relevance, provenance, retraction check, OA/PDF).\n"
            "3. Verify key DOIs with `verify_doi` and format bibliography entries with `format_citations`.\n"
            "4. Deliver a 6-section Master Literature Report with thematic clusters, evidence matrix, and verified citations.\n\n"
            f"{_SITAKA_INVARIANTS}"
        )

    if name == "sitaka_cite":
        draft = _clean_arg(args, "draft")
        style = _clean_arg(args, "citation_style", "apa7")
        language = _clean_arg(args, "language", "en")
        return (
            f"Execute Sitaka Mode B (Draft Citation Assistant) [style={style}, language={language}].\n\n"
            f"Draft to ground:\n{draft}\n\n"
            "Workflow:\n"
            "1. Extract each factual or theoretical claim requiring scholarly support.\n"
            "2. Call `search_papers` with `providers=[\"openalex\"]` first; use specialist providers or `crossref` only as a fallback. "
            "Run `verify_doi` on every cited DOI, and `resolve_identifier` for sources without one.\n"
            "3. Score claim-level relevance, tier page verification, and flag unsupported claims as [NEEDS_LITERATURE: ...].\n"
            "4. Format citations with `format_citations` and return paste-ready cited prose plus a 4-section citation analysis.\n\n"
            f"{_SITAKA_INVARIANTS}"
        )

    if name == "sitaka_doi":
        doi = _clean_arg(args, "doi")
        checks = []
        if title := _clean_arg(args, "expected_title"):
            checks.append(f"expected_title={title!r}")
        if author := _clean_arg(args, "expected_author"):
            checks.append(f"expected_author={author!r}")
        if year := _clean_arg(args, "expected_year"):
            checks.append(f"expected_year={year}")
        check_line = f"Mismatch checks: {', '.join(checks)}\n" if checks else ""
        return (
            f"Execute Sitaka Mode C (DOI Verification & Integrity Card) for: {doi}\n"
            f"{check_line}\n"
            "Workflow:\n"
            "1. Call `verify_doi` via sitaka-mcp with all supplied expected_* fields.\n"
            "2. Report the official status (VERIFIED / PARTIAL / UNVERIFIED / RETRACTED / METADATA_MISMATCH), "
            "canonical DOI URL, retraction notices, OA PDF availability, and any field discrepancies.\n"
            "3. Present the verified APA 7th, Chicago 17th, and BibTeX citations verbatim from tool output.\n\n"
            f"{_SITAKA_INVARIANTS}"
        )

    if name == "sitaka_gap":
        focus = _clean_arg(args, "focus")
        mode = _clean_arg(args, "mode", "gap_map")
        return (
            f"Execute Sitaka Mode D (Research Gap Analysis & Deep Revision) [mode={mode}].\n\n"
            f"Target focus:\n{focus}\n\n"
            "Workflow:\n"
            "1. Ground state-of-the-art claims via `search_papers` and `verify_doi` when additional evidence is needed.\n"
            "2. If mode='gap_map': map Epistemological, Ontological, and Axiological research gaps with concrete evidence links.\n"
            "3. If mode='revision_audit': run a 9-dimension substantive academic audit (argument, evidence, methodology, "
            "coherence, literature currency, citation integrity, limitations, contribution, clarity) with prioritized fixes.\n\n"
            f"{_SITAKA_INVARIANTS}"
        )

    if name == "sitaka_write":
        topic = _clean_arg(args, "topic")
        doc_format = _clean_arg(args, "format", "imrad")
        style = _clean_arg(args, "citation_style", "apa7")
        language = _clean_arg(args, "language", "en")
        return (
            f"Execute Sitaka Mode E (Academic Drafting & Research Design) "
            f"[format={doc_format}, style={style}, language={language}].\n\n"
            f"Brief:\n{topic}\n\n"
            "Workflow:\n"
            "1. Verify every source in the literature base via `verify_doi` or `search_papers` before drafting.\n"
            "2. Structure the draft according to the requested format with justified methodology and traceable claims.\n"
            "3. Format all citations via `format_citations` and mark any unverified gap with [NEEDS_LITERATURE: ...].\n\n"
            f"{_SITAKA_INVARIANTS}"
        )

    if name == "sitaka_polish":
        text = _clean_arg(args, "text")
        language = _clean_arg(args, "language", "en")
        strictness = _clean_arg(args, "strictness", "standard")
        return (
            f"Execute Sitaka Mode F (Bilingual Prose Polish & Anti-AI-Slop Audit) "
            f"[language={language}, strictness={strictness}].\n\n"
            f"Passage:\n{text}\n\n"
            "Workflow:\n"
            "1. Audit for AI-isms, English-to-Indonesian calques, bloated transitions, and rhythmic monotony.\n"
            "2. Rewrite cleanly while preserving every factual claim, statistic, quotation, and citation key unchanged.\n"
            "3. Provide concise before/after diagnostic notes without fabricating new references.\n\n"
            f"{_SITAKA_INVARIANTS}"
        )

    if name == "sitaka_publish":
        summary = _clean_arg(args, "manuscript_summary")
        venue_tier = _clean_arg(args, "venue_tier", "mixed")
        stage = _clean_arg(args, "stage", "targeting")
        return (
            f"Execute Sitaka Mode G (Journal Targeting, Peer-Review & Rebuttal) "
            f"[venue_tier={venue_tier}, stage={stage}].\n\n"
            f"Manuscript / Reviewer Input:\n{summary}\n\n"
            "Workflow:\n"
            "1. For 'targeting': recommend verified scope-aligned journals without inventing impact factors or SINTA ranks; "
            "check ABDC, CORE/ICORE, FNEGE, and Scopus metrics with `journal_rank_lookup`.\n"
            "2. For 'mock_review': simulate desk-reject screening and double-blind peer review with actionable criteria.\n"
            "3. For 'submission_pack': prepare cover letter, blinding checklist, CRediT/COI/ethics statements.\n"
            "4. For 'rebuttal': build a point-by-point reviewer response matrix with exact manuscript revisions.\n\n"
            f"{_SITAKA_INVARIANTS}"
        )

    if name == "sitaka_word":
        source_path = _clean_arg(args, "source_path")
        style = _clean_arg(args, "citation_style", "apa7")
        paper_size = _clean_arg(args, "paper_size", "a4")
        return (
            f"Execute Sitaka Mode H (Manuscript Compilation & Lossless DOCX Export) "
            f"[style={style}, paper_size={paper_size}].\n\n"
            f"Source path: {source_path}\n\n"
            "Workflow:\n"
            "1. Compile chapters into one unified Markdown manuscript and verify every in-text citation maps to a reference.\n"
            "2. Deduplicate references (0 orphan entries) and verify uncertain DOIs via `verify_doi`.\n"
            "3. Export losslessly to 1-column academic journal .docx format and run post-export integrity checks.\n\n"
            f"{_SITAKA_INVARIANTS}"
        )

    if name == "sitaka_audit":
        source_path = _clean_arg(args, "source_path")
        audit_scope = _clean_arg(args, "audit_scope", "full_manuscript")
        return (
            f"Execute Sitaka Mode I (Bibliography Audit & Claim Fact-Checking) "
            f"[audit_scope={audit_scope}].\n\n"
            f"Source path: {source_path}\n\n"
            "Workflow:\n"
            "1. Extract references and attributed claims using `skills/sitaka-audit/scripts/` and validate against JSON schemas.\n"
            "2. Verify reference existence and metadata via CrossRef/OpenAlex (`lookup_refs.py`, `check_existence.py`, `verify_doi`).\n"
            "3. When attributed claims are present (and audit_scope != 'references_only'), fact-check claims against full-text PDFs.\n"
            "4. Deliver a verified audit report (fabricated/mismatched/retracted refs + claim verdicts) and optional sidecar viewer handoff.\n\n"
            f"{_SITAKA_INVARIANTS}"
        )

    if name == "sitaka_extract":
        target = _clean_arg(args, "target")
        stage = _clean_arg(args, "stage", "end_to_end")
        output_format = _clean_arg(args, "output_format", "json")
        return (
            f"Execute Sitaka Mode J (Full-Text Acquisition, PDF Decomposition & Dataset Curation) "
            f"[stage={stage}, output_format={output_format}].\n\n"
            f"Target: {target}\n\n"
            "Workflow:\n"
            "1. Acquire full-text PDFs/XML/supplements (`skills/sitaka-extract/scripts/get_papers.py`) when starting from identifiers.\n"
            "2. Decompose PDFs and supplements into structured text, tables, figures, and `paper_manifest.json` (`process_paper.py`).\n"
            "3. Curate structured records with verbatim quotes and run `verify_provenance.py`, exporting to the requested output format.\n\n"
            f"{_SITAKA_INVARIANTS}"
        )

    if name == "sitaka_mendeley":
        source_path = _clean_arg(args, "source_path")
        style = _clean_arg(args, "style", "apa-7th.csl")
        word_field = _clean_arg(args, "word_field", "none")
        return (
            f"Execute Sitaka Mode K (Mendeley Library & CSL Citations) "
            f"[style={style}, word_field={word_field}].\n\n"
            f"Source / target:\n{source_path}\n\n"
            "Workflow:\n"
            "1. Resolve entries from `mendeley-mcp`, local `.bib`/`.ris`/CSL-JSON, or `sitaka-mcp` (`verify_doi`/`format_citations`).\n"
            "2. Run `csl_cite.py --strict` to render `[@key]` markers with zero unresolved keys and 1:1 bibliography parity.\n"
            "3. Hand `_Footnoted.md` (`[^N]`) to `/sitaka-word` for final layout, or emit Cite-O-Matic fields when `word_field='csl'`.\n\n"
            f"{_SITAKA_INVARIANTS}"
        )

    return ""


def get_prompt_messages(
    name: str,
    arguments: Optional[dict[str, Any]] = None,
) -> tuple[Optional[dict[str, Any]], Optional[tuple[int, str]]]:
    """Validate prompt name/arguments and render MCP prompts/get result."""
    canonical_name = _PROMPT_ALIASES.get(name, name)
    prompt_def = _PROMPTS_BY_NAME.get(canonical_name)
    if prompt_def is None:
        return None, (-32602, f"Unknown prompt: {name!r}.")

    args = arguments if isinstance(arguments, dict) else {}
    for arg_spec in prompt_def.get("arguments", []):
        if arg_spec.get("required"):
            arg_name = str(arg_spec["name"])
            if not _clean_arg(args, arg_name):
                return None, (-32602, f"Missing required argument '{arg_name}' for prompt '{name}'.")

    body = _render_prompt_body(canonical_name, args)
    return (
        {
            "description": prompt_def["description"],
            "messages": [
                {
                    "role": "user",
                    "content": {"type": "text", "text": body},
                }
            ],
        },
        None,
    )


def _rank_matches(candidates: list[str], query: str) -> list[str]:
    needle = query.strip().lower()
    if not needle:
        return list(candidates)
    prefix = [c for c in candidates if c.lower().startswith(needle)]
    substring = [c for c in candidates if needle in c.lower() and not c.lower().startswith(needle)]
    return prefix + substring


def _complete_provider_csv(raw_value: str) -> list[str]:
    all_ids = sorted(PROVIDER_SPECS_BY_ID.keys())
    if "," not in raw_value:
        return _rank_matches(all_ids, raw_value)
    head, _, tail = raw_value.rpartition(",")
    used = {tok.strip().lower() for tok in head.split(",") if tok.strip()}
    remaining = [pid for pid in all_ids if pid not in used]
    matched = _rank_matches(remaining, tail)
    prefix = head.rstrip()
    return [f"{prefix},{pid}" if prefix else pid for pid in matched]


def complete_argument(
    ref: Any,
    argument: Any,
    context: Optional[dict[str, Any]] = None,
) -> tuple[Optional[dict[str, Any]], Optional[tuple[int, str]]]:
    """Resolve MCP 2025-06-18 completion/complete for ref/resource and ref/prompt."""
    del context  # Reserved for context-aware completion extensions.

    if not isinstance(ref, dict):
        return None, (-32602, "Parameter 'ref' must be an object.")
    if not isinstance(argument, dict):
        return None, (-32602, "Parameter 'argument' must be an object.")

    arg_name = argument.get("name")
    arg_value = argument.get("value", "")
    if not isinstance(arg_name, str) or not arg_name.strip():
        return None, (-32602, "Parameter 'argument.name' must be a non-empty string.")
    if not isinstance(arg_value, str):
        return None, (-32602, "Parameter 'argument.value' must be a string.")

    ref_type = ref.get("type")
    if ref_type == "ref/resource":
        uri = ref.get("uri")
        if uri != "sitaka://providers/{provider_id}":
            return None, (-32602, f"Unknown resource template URI for completion: {uri!r}.")
        if arg_name == "provider_id":
            matches = _rank_matches(sorted(PROVIDER_SPECS_BY_ID.keys()), arg_value)
        else:
            matches = []
    elif ref_type == "ref/prompt":
        raw_prompt_name = ref.get("name")
        prompt_name = _PROMPT_ALIASES.get(raw_prompt_name, raw_prompt_name) if isinstance(raw_prompt_name, str) else raw_prompt_name
        if not isinstance(prompt_name, str) or prompt_name not in _PROMPTS_BY_NAME:
            return None, (-32602, f"Unknown prompt for completion: {raw_prompt_name!r}.")
        if prompt_name == "sitaka_research" and arg_name == "providers":
            matches = _complete_provider_csv(arg_value)
        else:
            options = list(_PROMPT_COMPLETIONS.get(prompt_name, {}).get(arg_name, ()))
            matches = _rank_matches(options, arg_value)
    else:
        return None, (-32602, f"Unsupported completion ref type: {ref_type!r}.")

    total = len(matches)
    page = matches[:MAX_COMPLETION_VALUES]
    return (
        {
            "completion": {
                "values": page,
                "total": total,
                "hasMore": total > MAX_COMPLETION_VALUES,
            }
        },
        None,
    )
