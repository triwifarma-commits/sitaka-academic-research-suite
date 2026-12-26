"""Zero-dependency async MCP stdio server (JSON-RPC 2.0, MCP 2025-06-18) for Sitaka."""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, Optional, TextIO

from . import __version__
from . import config as _config
from .citations import VALID_CITATION_STYLES, format_all_citations
from .config import (
    PROVIDER_SPECS_BY_ID,
    _read_dotenv_file,
    filter_dotenv_values,
    is_valid_env_value,
    load_env,
    redact_secrets,
)
from .journal_ranks import lookup_journal_rank
from .mcp_prompts import PROMPT_DEFINITIONS, complete_argument, get_prompt_messages
from .models import PaperRecord
from .providers.registry import PROVIDERS, collect_doctor_status, list_provider_statuses, search_all
from .resolver import VALID_ID_TYPES, resolve_identifier, verify_doi
from .setup_core import (
    get_wizard_state,
    live_test_key,
    live_test_openaire_client_credentials,
    preview_or_apply_stage4_mcp,
    preview_or_apply_uninstall_mcp,
    resolve_assets_root,
    run_mendeley_login_action,
    save_env_updates,
    save_shared_email,
    test_wizard_key,
)
from .shamela import VALID_DIFFICULTIES, open_shamela_page, search_shamela
from .supp_ai import query_supp_ai
from .update_check import check_for_update

SUPPORTED_PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
RFC5424_LOG_LEVELS = ("debug", "info", "notice", "warning", "error", "critical", "alert", "emergency")
_LOG_LEVEL_RANK = {lvl: idx for idx, lvl in enumerate(RFC5424_LOG_LEVELS)}


def _mcp_prompts_disabled() -> bool:
    """Return True when MCP prompt templates are disabled via SITAKA_DISABLE_MCP_PROMPTS."""
    return os.environ.get("SITAKA_DISABLE_MCP_PROMPTS", "").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }

_PROVIDER_DOC_ALIASES = {
    "web_of_science": "wos",
}

_READ_ONLY_REMOTE = {
    "readOnlyHint": True,
    "destructiveHint": False,
    "idempotentHint": True,
    "openWorldHint": True,
}
_READ_ONLY_LOCAL = {
    "readOnlyHint": True,
    "destructiveHint": False,
    "idempotentHint": True,
    "openWorldHint": False,
}
_WRITE_LOCAL = {
    "readOnlyHint": False,
    "destructiveHint": False,
    "idempotentHint": True,
    "openWorldHint": False,
}

SETUP_WIZARD_APP_URI = "ui://sitaka/setup-wizard.html"
SETUP_WIZARD_APP_MIME = "text/html;profile=mcp-app"
_SETUP_WIZARD_STAGES = ("overview", "stage1", "stage2", "stage3", "stage4", "stage5")
_SETUP_APP_META_PANE = {
    "ui": {"resourceUri": SETUP_WIZARD_APP_URI},
    "com.google.antigravity/ui": {
        "entrypoints": [
            {"type": "aux_pane", "title": "Sitaka Setup Wizard", "hideFloatingComposer": True},
            {"type": "global", "title": "Sitaka Setup Wizard"},
        ]
    },
}
_APP_ONLY_META = {"ui": {"visibility": ["app"]}}

SERVER_INSTRUCTIONS = (
    "Sitaka Unified Academic Research MCP server: concurrent 25-provider literature search with "
    "Phase-2 DOI enrichment, exact DOI verification and retraction/mismatch checks, multi-identifier "
    "resolution (DOI/PMID/PMCID/arXiv), zero-hallucination APA 7th/Chicago 17th/BibTeX citation "
    "formatting, SUPP.AI supplement-drug interaction lookup, venue ranks (ABDC, CORE/ICORE, FNEGE, Scopus metrics), and official Maktabah Shamela classical "
    "Arabic & Islamic text search/page verification."
)

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "search_papers",
        "title": "Search Academic Papers (25 Providers)",
        "description": (
            "Search scholarly literature concurrently across 25 academic providers "
            "(OpenAlex, Crossref, arXiv, PubMed, PMC, Semantic Scholar, CORE, NASA ADS/SciX, "
            "Scopus, Springer Nature, IEEE Xplore, Google Scholar, Web of Science, DataCite, PLOS, etc.) "
            "with non-destructive deduplication, Phase-2 DOI enrichment (Unpaywall PDF & OpenCitations counts), "
            "optional filtering/sorting, and compact LLM-friendly output."
        ),
        "annotations": _READ_ONLY_REMOTE,
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query string or DOI."},
                "limit": {
                    "type": "integer",
                    "description": "Maximum results per provider (1-50, default 5).",
                    "default": 5,
                    "minimum": 1,
                    "maximum": 50,
                },
                "providers": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional list of provider IDs (e.g. ['openalex', 'arxiv', 'pmc']).",
                },
                "tier": {
                    "type": "string",
                    "enum": ["free", "balanced", "full"],
                    "description": "Optional SITAKA_TIER_MODE override ('free', 'balanced', or 'full').",
                },
                "year_from": {
                    "type": "integer",
                    "description": "Optional inclusive minimum publication year filter.",
                    "minimum": 1400,
                    "maximum": 2100,
                },
                "year_to": {
                    "type": "integer",
                    "description": "Optional inclusive maximum publication year filter.",
                    "minimum": 1400,
                    "maximum": 2100,
                },
                "open_access_only": {
                    "type": "boolean",
                    "description": "If true, retain only open-access papers or papers with a verified PDF URL.",
                    "default": False,
                },
                "sort_by": {
                    "type": "string",
                    "enum": ["relevance", "citations", "year"],
                    "description": "Sort order for deduplicated papers (default 'relevance').",
                    "default": "relevance",
                },
                "compact": {
                    "type": "boolean",
                    "description": "Omit null extended metadata fields to save context tokens (default true).",
                    "default": True,
                },
                "include_abstracts": {
                    "type": "boolean",
                    "description": "Include abstracts in returned paper records (default true; set false for compact scans).",
                    "default": True,
                },
            },
            "required": ["query"],
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "total_unique": {"type": "integer"},
                "total_before_filters": {"type": "integer"},
                "papers": {"type": "array", "items": {"type": "object"}},
                "provider_summary": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["query", "total_unique", "papers", "provider_summary"],
        },
    },
    {
        "name": "verify_doi",
        "title": "Verify DOI & Metadata Integrity Card",
        "description": (
            "Verify a DOI or DOI URL via exact authoritative registry lookups (Crossref, OpenAlex, DataCite, "
            "Unpaywall, OpenCitations), detect retractions/notices and open-access PDFs, optionally check "
            "user-supplied title/author/year claims for metadata mismatch, and return verified APA 7th, "
            "Chicago 17th, and BibTeX citations."
        ),
        "annotations": _READ_ONLY_REMOTE,
        "inputSchema": {
            "type": "object",
            "properties": {
                "doi": {"type": "string", "description": "DOI string or URL (e.g. '10.1038/nature12373' or 'https://doi.org/...')."},
                "expected_title": {"type": "string", "description": "Optional expected title to detect metadata mismatch."},
                "expected_author": {"type": "string", "description": "Optional expected author name/surname to detect mismatch."},
                "expected_year": {
                    "type": "integer",
                    "description": "Optional expected publication year to detect mismatch (1-year tolerance).",
                    "minimum": 1400,
                    "maximum": 2100,
                },
                "include_citations": {
                    "type": "boolean",
                    "description": "Include formatted APA 7th, Chicago 17th, and BibTeX citations (default true).",
                    "default": True,
                },
                "verbose": {
                    "type": "boolean",
                    "description": "Return full per-provider summary diagnostics instead of compact sources_checked (default false).",
                    "default": False,
                },
            },
            "required": ["doi"],
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "status": {
                    "type": "string",
                    "enum": ["VERIFIED", "PARTIAL", "UNVERIFIED", "RETRACTED", "METADATA_MISMATCH"],
                },
                "canonical_doi": {"type": ["string", "null"]},
                "doi_url": {"type": ["string", "null"]},
                "paper": {"type": ["object", "null"]},
                "integrity": {"type": "object"},
                "mismatch_report": {"type": "object"},
                "citations": {"type": ["object", "null"]},
                "provider_summary": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["status", "canonical_doi", "integrity", "mismatch_report", "provider_summary"],
        },
    },
    {
        "name": "resolve_identifier",
        "title": "Resolve Scholarly Identifier (DOI/PMID/PMCID/arXiv)",
        "description": (
            "Resolve a scholarly identifier (DOI, PMID, PMCID, or arXiv ID/URL) via exact provider endpoints, "
            "merge corroborating metadata non-destructively, enrich OA PDF/citations when a DOI is found, "
            "and emit verified citations."
        ),
        "annotations": _READ_ONLY_REMOTE,
        "inputSchema": {
            "type": "object",
            "properties": {
                "identifier": {
                    "type": "string",
                    "description": "DOI, PMCID (PMC...), arXiv ID/URL, or PMID (prefix 'pmid:' or set id_type='pmid').",
                },
                "id_type": {
                    "type": "string",
                    "enum": list(VALID_ID_TYPES),
                    "description": "Identifier type ('auto', 'doi', 'pmid', 'pmcid', or 'arxiv'; default 'auto').",
                    "default": "auto",
                },
                "include_citations": {
                    "type": "boolean",
                    "description": "Include formatted APA 7th, Chicago 17th, and BibTeX citations (default true).",
                    "default": True,
                },
                "verbose": {
                    "type": "boolean",
                    "description": "Return full per-provider summary diagnostics instead of compact sources_checked (default false).",
                    "default": False,
                },
            },
            "required": ["identifier"],
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "found": {"type": "boolean"},
                "id_type": {"type": ["string", "null"]},
                "canonical_id": {"type": ["string", "null"]},
                "paper": {"type": ["object", "null"]},
                "citations": {"type": ["object", "null"]},
                "provider_summary": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["found", "id_type", "canonical_id", "provider_summary"],
        },
    },
    {
        "name": "format_citations",
        "title": "Format Citations (APA 7th / Chicago 17th / BibTeX / RIS)",
        "description": (
            "Deterministically format a verified paper metadata object into APA 7th (reference + in-text), "
            "Chicago 17th (full note + short note), BibTeX, and/or RIS without fabricating missing fields."
        ),
        "annotations": _READ_ONLY_LOCAL,
        "inputSchema": {
            "type": "object",
            "properties": {
                "paper": {
                    "type": "object",
                    "description": "Paper metadata object (PaperRecord fields: title, authors, year, venue, volume, issue, pages, doi, url, publisher, publication_type, arxiv_id).",
                    "properties": {
                        "title": {"type": "string"},
                        "authors": {"type": "array", "items": {"type": "string"}},
                        "year": {"type": ["integer", "null"]},
                        "doi": {"type": ["string", "null"]},
                        "venue": {"type": ["string", "null"]},
                        "volume": {"type": ["string", "null"]},
                        "issue": {"type": ["string", "null"]},
                        "pages": {"type": ["string", "null"]},
                        "publisher": {"type": ["string", "null"]},
                        "url": {"type": ["string", "null"]},
                        "publication_type": {"type": ["string", "null"]},
                        "arxiv_id": {"type": ["string", "null"]},
                    },
                    "required": ["title"],
                },
                "styles": {
                    "type": "array",
                    "items": {"type": "string", "enum": list(VALID_CITATION_STYLES)},
                    "description": "Optional subset of citation styles (default all: ['apa7', 'chicago17', 'bibtex', 'ris']).",
                },
            },
            "required": ["paper"],
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "apa7": {"type": "object"},
                "chicago17": {"type": "object"},
                "bibtex": {"type": "string"},
                "ris": {"type": "string"},
                "missing_fields": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["missing_fields"],
        },
    },
    {
        "name": "list_providers",
        "title": "List 25 Academic Providers",
        "description": (
            "List all 25 Sitaka academic providers with access models, credentials, MCP templates, and live status. "
            "Supports optional filtering by tier, status, or access_model."
        ),
        "annotations": _READ_ONLY_LOCAL,
        "inputSchema": {
            "type": "object",
            "properties": {
                "tier": {
                    "type": "string",
                    "enum": ["free", "free_key", "commercial"],
                    "description": "Optional tier filter.",
                },
                "status": {
                    "type": "string",
                    "enum": ["READY", "NEEDS_EMAIL", "NEEDS_API_KEY"],
                    "description": "Optional live configuration status filter.",
                },
                "access_model": {
                    "type": "string",
                    "enum": [
                        "free_no_key",
                        "free_personal_key",
                        "freemium_key",
                        "institutional_email_key",
                        "paid_only",
                    ],
                    "description": "Optional access model filter.",
                },
            },
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "total": {"type": "integer"},
                "providers": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["total", "providers"],
        },
    },
    {
        "name": "doctor",
        "title": "Sitaka Environment Diagnostics",
        "description": (
            "Inspect loaded .env path, active tier/branch modes, SUPP.AI mode, MCP CLI tools "
            "(uv, uvx, git, npx), runtime info, and missing credentials."
        ),
        "annotations": _READ_ONLY_LOCAL,
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "env_path": {"type": ["string", "null"]},
                "ready_count": {"type": "integer"},
                "total_providers": {"type": "integer"},
                "ready_providers": {"type": "array", "items": {"type": "string"}},
                "needs_email": {"type": "array", "items": {"type": "object"}},
                "needs_api_key": {"type": "array", "items": {"type": "object"}},
                "modes": {"type": "object"},
                "tools": {"type": "object"},
                "supp_ai": {"type": "object"},
                "server_version": {"type": "string"},
                "python_version": {"type": "string"},
                "update": {"type": ["object", "null"]},
            },
            "required": ["ready_count", "total_providers", "modes", "tools"],
        },
    },
    {
        "name": "supp_ai_lookup",
        "title": "SUPP.AI Supplement-Drug Interactions",
        "description": (
            "Look up supplement-drug interactions and clinical study evidence via SUPP.AI "
            "(uses local SUPP_AI_DATA_DIR SQLite index when configured, or free live REST API)."
        ),
        "annotations": _READ_ONLY_REMOTE,
        "inputSchema": {
            "type": "object",
            "properties": {
                "agent": {"type": "string", "description": "Supplement or drug name, or UMLS CUI (e.g. 'ginkgo')."},
                "with_agent": {
                    "type": "string",
                    "description": "Optional second drug/supplement name or CUI to retrieve pair evidence.",
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum interactions or evidence papers (1-50, default 10).",
                    "default": 10,
                    "minimum": 1,
                    "maximum": 50,
                },
                "online": {
                    "type": "boolean",
                    "description": "Force live supp.ai REST API even if SUPP_AI_DATA_DIR is set.",
                    "default": False,
                },
            },
            "required": ["agent"],
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string"},
            },
        },
    },
    {
        "name": "journal_rank_lookup",
        "title": "Journal & Conference Rank Lookup",
        "description": (
            "Look up a journal or conference rank in the official ABDC Journal Quality List (business), "
            "CORE journal ranks (computing, final 2020 edition), ICORE conference ranks, FNEGE (management), and "
            "the user's local CSV lists, plus SJR, SNIP, and CiteScore from Scopus (SCOPUS_API_KEY). Matches only an "
            "exact ISSN, title, or conference acronym; 'not_found' means unlisted, never a low rank. "
            "Ranks describe the venue and are not evidence of a paper's quality."
        ),
        "annotations": _READ_ONLY_REMOTE,
        "inputSchema": {
            "type": "object",
            "properties": {
                "issn": {
                    "type": "string",
                    "description": "Print or online ISSN (e.g. '0001-4273'). Preferred for journals.",
                },
                "issns": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "All known print and online ISSNs for the journal (e.g. from PaperRecord.issns).",
                },
                "name": {
                    "type": "string",
                    "description": "Full journal/conference title or conference acronym (e.g. 'ICSE').",
                },
            },
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "object"},
                "results": {"type": "array", "items": {"type": "object"}},
            },
        },
    },
    {
        "name": "shamela_search",
        "title": "Search Maktabah al-Shamela (8,000+ Classical Texts)",
        "description": (
            "Search 8,000+ classical Arabic and Islamic books (tafsir, hadith, fiqh, usul, aqidah, "
            "history, Arabic grammar/literature) via the official Maktabah Shamela Remote MCP "
            "(https://mcp.shamela.ws) with ranked evidence excerpts and verified page URLs."
        ),
        "annotations": _READ_ONLY_REMOTE,
        "inputSchema": {
            "type": "object",
            "properties": {
                "keywords": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Short Arabic or classical phrases to search (at least one non-empty string).",
                },
                "difficulty": {
                    "type": "string",
                    "enum": list(VALID_DIFFICULTIES),
                    "description": "Search depth: 'easy', 'medium' (default), or 'hard'.",
                    "default": "medium",
                },
                "author_queries": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional author name(s) explicitly requested.",
                },
                "book_queries": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional book title(s) explicitly requested.",
                },
                "category_ids": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "description": "Optional Shamela category IDs.",
                },
                "cursor": {
                    "type": "string",
                    "description": "Optional pagination cursor returned by a prior call.",
                },
            },
            "required": ["keywords"],
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "endpoint": {"type": "string"},
                "keywords": {"type": "array"},
                "layers": {"type": "array"},
                "evidence": {"type": "object"},
            },
        },
    },
    {
        "name": "shamela_open",
        "title": "Open Maktabah al-Shamela Book Page",
        "description": (
            "Open a specific page from Maktabah al-Shamela by book_id and page_id via official "
            "Shamela Remote MCP and return verbatim text alongside its canonical shamela.ws link."
        ),
        "annotations": _READ_ONLY_REMOTE,
        "inputSchema": {
            "type": "object",
            "properties": {
                "book_id": {"type": "integer", "minimum": 1, "description": "Shamela numeric book ID."},
                "page_id": {"type": "integer", "minimum": 1, "description": "Shamela numeric page ID."},
                "max_chars": {"type": "integer", "minimum": 100, "description": "Optional character cap."},
                "cursor": {"type": "string", "description": "Optional continuation cursor."},
            },
            "required": ["book_id", "page_id"],
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "book_id": {"type": "integer"},
                "page_id": {"type": "integer"},
                "url": {"type": "string"},
            },
        },
    },
    {
        "name": "open_setup_wizard",
        "title": "Sitaka Setup Wizard",
        "description": (
            "Open the interactive Sitaka 4-Stage Setup Wizard MCP App (25-provider status overview, "
            "shared polite-pool email, API key packages with live 3-state validation, API branch modes, "
            "and Stage 4 MCP Auto-Setup with dry-run preview & atomic host merge)."
        ),
        "annotations": _READ_ONLY_LOCAL,
        "_meta": _SETUP_APP_META_PANE,
        "inputSchema": {
            "type": "object",
            "properties": {
                "initial_stage": {
                    "type": "string",
                    "enum": list(_SETUP_WIZARD_STAGES),
                    "description": "Optional initial tab ('overview', 'stage1', 'stage2', 'stage3', 'stage4', or 'stage5').",
                },
            },
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "env_path": {"type": "string"},
                "ready_count": {"type": "integer"},
                "total_providers": {"type": "integer"},
                "providers": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["env_path", "ready_count", "total_providers", "providers"],
        },
    },
    {
        "name": "setup_wizard_get_state",
        "title": "Setup Wizard: Get Masked State",
        "description": "App-only: retrieve masked 25-provider status, branch modes, and MCP catalogs.",
        "annotations": _READ_ONLY_LOCAL,
        "_meta": _APP_ONLY_META,
        "inputSchema": {"type": "object", "properties": {}},
        "outputSchema": {
            "type": "object",
            "properties": {
                "env_path": {"type": "string"},
                "ready_count": {"type": "integer"},
                "total_providers": {"type": "integer"},
                "providers": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["env_path", "ready_count", "total_providers", "providers"],
        },
    },
    {
        "name": "setup_wizard_save_email",
        "title": "Setup Wizard: Save Shared Email",
        "description": "App-only: validate and apply shared polite-pool email to CROSSREF_EMAIL, UNPAYWALL_EMAIL, and NCBI_EMAIL.",
        "annotations": _WRITE_LOCAL,
        "_meta": _APP_ONLY_META,
        "inputSchema": {
            "type": "object",
            "properties": {
                "email": {"type": "string", "description": "Academic/active email address."},
            },
            "required": ["email"],
        },
        "outputSchema": {
            "type": "object",
            "properties": {"ok": {"type": "boolean"}, "message": {"type": "string"}, "state": {"type": "object"}},
            "required": ["ok"],
        },
    },
    {
        "name": "setup_wizard_test_key",
        "title": "Setup Wizard: Live Test Credential",
        "description": "App-only: run a 3-state live validation ping ('valid'/'invalid'/'unverified') for a Sitaka credential.",
        "annotations": _READ_ONLY_REMOTE,
        "_meta": _APP_ONLY_META,
        "inputSchema": {
            "type": "object",
            "properties": {
                "var": {"type": "string", "description": "Environment variable name (e.g. 'OPENALEX_API_KEY')."},
                "value": {"type": "string", "description": "Credential value to test (optional when use_saved=true)."},
                "secondary_value": {"type": "string", "description": "Optional client_secret when var='OPENAIRE_CLIENT_ID'."},
                "use_saved": {"type": "boolean", "description": "When true and value is omitted, test the currently saved credential in .env."},
            },
            "required": ["var"],
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "status": {"type": "string", "enum": ["valid", "invalid", "unverified"]},
                "message": {"type": "string"},
            },
            "required": ["status", "message"],
        },
    },
    {
        "name": "setup_wizard_save_env",
        "title": "Setup Wizard: Save Environment Updates",
        "description": "App-only: validate and atomically persist allowed .env variables.",
        "annotations": _WRITE_LOCAL,
        "_meta": _APP_ONLY_META,
        "inputSchema": {
            "type": "object",
            "properties": {
                "updates": {
                    "type": "object",
                    "additionalProperties": {"type": "string"},
                    "description": "Mapping of allowed .env keys to values.",
                },
            },
            "required": ["updates"],
        },
        "outputSchema": {
            "type": "object",
            "properties": {"ok": {"type": "boolean"}, "message": {"type": "string"}, "state": {"type": "object"}},
            "required": ["ok"],
        },
    },
    {
        "name": "setup_wizard_preview_mcp",
        "title": "Setup Wizard: Preview Stage 4 MCP Merge",
        "description": "App-only: generate a redacted dry-run preview for Stage 4 MCP host configuration without writing files.",
        "annotations": _READ_ONLY_LOCAL,
        "_meta": _APP_ONLY_META,
        "inputSchema": {
            "type": "object",
            "properties": {
                "mcps": {"type": "array", "items": {"type": "string"}},
                "hosts": {"type": "array", "items": {"type": "string"}},
                "install_skills": {"type": "boolean", "default": False},
                "include_shared_skills": {"type": "boolean", "default": False},
            },
            "required": ["mcps", "hosts"],
        },
        "outputSchema": {
            "type": "object",
            "properties": {"ok": {"type": "boolean"}, "dry_run": {"type": "boolean"}, "preview": {"type": "object"}},
            "required": ["ok"],
        },
    },
    {
        "name": "setup_wizard_apply_mcp",
        "title": "Setup Wizard: Apply Stage 4 MCP Merge",
        "description": "App-only: install/merge selected MCP servers (and optional Skills/GSD) into selected hosts with timestamped backups.",
        "annotations": _WRITE_LOCAL,
        "_meta": _APP_ONLY_META,
        "inputSchema": {
            "type": "object",
            "properties": {
                "mcps": {"type": "array", "items": {"type": "string"}},
                "hosts": {"type": "array", "items": {"type": "string"}},
                "install_skills": {"type": "boolean", "default": False},
                "include_shared_skills": {"type": "boolean", "default": False},
            },
            "required": ["mcps", "hosts"],
        },
        "outputSchema": {
            "type": "object",
            "properties": {"ok": {"type": "boolean"}, "dry_run": {"type": "boolean"}, "results": {"type": "array"}},
            "required": ["ok"],
        },
    },
    {
        "name": "setup_wizard_uninstall_mcp",
        "title": "Setup Wizard: Uninstall MCP Servers",
        "description": (
            "App-only: preview (dry_run, default) or remove selected MCP entries from selected hosts with timestamped "
            "backups. Never deletes saved Mendeley credentials."
        ),
        "annotations": {**_WRITE_LOCAL, "destructiveHint": True},
        "_meta": _APP_ONLY_META,
        "inputSchema": {
            "type": "object",
            "properties": {
                "mcps": {"type": "array", "items": {"type": "string"}},
                "hosts": {"type": "array", "items": {"type": "string"}},
                "dry_run": {"type": "boolean", "default": True},
                "remove_venv": {"type": "boolean", "default": False},
            },
            "required": ["mcps", "hosts"],
        },
        "outputSchema": {
            "type": "object",
            "properties": {"ok": {"type": "boolean"}, "dry_run": {"type": "boolean"}, "results": {"type": "array"}},
            "required": ["ok"],
        },
    },
    {
        "name": "setup_wizard_mendeley_login",
        "title": "Setup Wizard: Mendeley Login",
        "description": (
            "App-only: install mendeley-mcp or manage Mendeley login helper actions. "
            "Never returns or logs the secret."
        ),
        "annotations": {**_WRITE_LOCAL, "openWorldHint": True},
        "_meta": _APP_ONLY_META,
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["install", "start", "status", "cancel"]},
                "client_id": {"type": "string"},
                "client_secret": {"type": "string"},
            },
            "required": ["action"],
        },
        "outputSchema": {
            "type": "object",
            "properties": {"ok": {"type": "boolean"}, "status": {"type": "string"}, "message": {"type": "string"}},
            "required": ["ok"],
        },
    },
]

STATIC_RESOURCES: list[dict[str, Any]] = [
    {
        "uri": "sitaka://providers",
        "name": "Sitaka 25 Academic Providers",
        "description": "Live catalog of all 25 Sitaka scholarly providers, access models, credentials, and status.",
        "mimeType": "application/json",
    },
    {
        "uri": "sitaka://config/status",
        "name": "Sitaka Configuration & Diagnostics",
        "description": "Active .env path, tier/branch modes, SUPP.AI mode, tool availability, and missing keys.",
        "mimeType": "application/json",
    },
    {
        "uri": SETUP_WIZARD_APP_URI,
        "name": "Sitaka Setup Wizard UI",
        "description": "Interactive 4-stage setup wizard and MCP auto-setup app for Sitaka.",
        "mimeType": SETUP_WIZARD_APP_MIME,
        "_meta": {"ui": {"prefersBorder": False}},
    },
]

RESOURCE_TEMPLATES: list[dict[str, Any]] = [
    {
        "uriTemplate": "sitaka://providers/{provider_id}",
        "name": "Sitaka Provider Detail",
        "description": "Detailed specification, live status, and documentation for a single Sitaka provider ID.",
        "mimeType": "application/json",
    },
]

ProgressCallback = Callable[[float, Optional[float], Optional[str]], Awaitable[None]]


_INITIAL_HOST_ENV_KEYS: Optional[frozenset[str]] = None
_LAST_ENV_SIGNATURE: Optional[tuple[tuple[str, int], ...]] = None
_LOADED_DOTENV_KEYS: set[str] = set()


def _reset_env_reload_state() -> None:
    """Reset module-level .env mtime tracking (primarily for tests)."""
    global _INITIAL_HOST_ENV_KEYS, _LAST_ENV_SIGNATURE, _LOADED_DOTENV_KEYS
    _INITIAL_HOST_ENV_KEYS = None
    _LAST_ENV_SIGNATURE = None
    _LOADED_DOTENV_KEYS = set()


def _candidate_env_paths() -> list[Path]:
    raw_candidates = (
        Path.cwd() / ".env",
        Path.home() / ".config" / "sitaka-research" / ".env",
        _config.REPO_ROOT / ".env",
    )
    candidates: list[Path] = []
    seen: set[Path] = set()
    for p in raw_candidates:
        try:
            resolved = p.resolve()
        except OSError:
            resolved = p
        if resolved not in seen:
            seen.add(resolved)
            candidates.append(p)
    return candidates


def _refresh_env_if_changed() -> None:
    """Load .env on first call and reload automatically if any candidate .env changes on disk.

    Process-level environment variables already present before the first load are preserved.
    """
    global _INITIAL_HOST_ENV_KEYS, _LAST_ENV_SIGNATURE, _LOADED_DOTENV_KEYS

    candidates = _candidate_env_paths()
    sig_items: list[tuple[str, int]] = []
    existing: list[Path] = []
    for path in candidates:
        try:
            if path.is_file():
                st = path.stat()
                sig_items.append((str(path), st.st_mtime_ns))
                existing.append(path)
        except OSError:
            continue
    signature = tuple(sig_items)

    if _INITIAL_HOST_ENV_KEYS is None:
        _INITIAL_HOST_ENV_KEYS = frozenset(os.environ.keys())
        load_env()
        loaded_keys: set[str] = set()
        for path in existing:
            filtered = filter_dotenv_values(path, _read_dotenv_file(path))
            for k in filtered:
                if k not in _INITIAL_HOST_ENV_KEYS:
                    loaded_keys.add(k)
        _LOADED_DOTENV_KEYS = loaded_keys
        _LAST_ENV_SIGNATURE = signature
        return

    if signature == _LAST_ENV_SIGNATURE:
        return

    merged: dict[str, str] = {}
    for path in existing:
        filtered = filter_dotenv_values(path, _read_dotenv_file(path))
        for k, v in filtered.items():
            if k not in merged or (not is_valid_env_value(merged[k]) and is_valid_env_value(v)):
                merged[k] = v

    host_keys = _INITIAL_HOST_ENV_KEYS
    for stale_key in list(_LOADED_DOTENV_KEYS):
        if stale_key not in merged and stale_key not in host_keys:
            os.environ.pop(stale_key, None)

    new_loaded: set[str] = set()
    for k, v in merged.items():
        if k not in host_keys:
            os.environ[k] = v
            new_loaded.add(k)

    _LOADED_DOTENV_KEYS = new_loaded
    _LAST_ENV_SIGNATURE = signature


def _doctor_payload() -> dict[str, Any]:
    payload = collect_doctor_status()
    update_info = check_for_update()
    if update_info is not None:
        payload["update"] = update_info
    return payload


def _tool_result(payload: Any, *, is_error: bool = False) -> dict[str, Any]:
    text = json.dumps(payload, indent=2, ensure_ascii=False)
    res: dict[str, Any] = {
        "content": [{"type": "text", "text": text}],
        "isError": is_error,
    }
    if not is_error and isinstance(payload, dict):
        res["structuredContent"] = payload
    return res


def _parse_int_param(
    raw: Any,
    name: str,
    *,
    default: Optional[int] = None,
    min_val: Optional[int] = None,
    max_val: Optional[int] = None,
    clamp: bool = False,
) -> tuple[Optional[int], Optional[str]]:
    if raw is None:
        return default, None
    if isinstance(raw, bool):
        return None, f"Parameter '{name}' must be an integer, not a boolean."
    try:
        val = int(raw)
        if isinstance(raw, float) and raw != float(val):
            return None, f"Parameter '{name}' must be an integer."
    except (TypeError, ValueError):
        return None, f"Parameter '{name}' must be an integer."
    if clamp:
        if min_val is not None:
            val = max(min_val, val)
        if max_val is not None:
            val = min(max_val, val)
        return val, None
    if min_val is not None and val < min_val:
        return None, f"Parameter '{name}' must be >= {min_val}."
    if max_val is not None and val > max_val:
        return None, f"Parameter '{name}' must be <= {max_val}."
    return val, None


def _parse_bool_param(raw: Any, name: str, *, default: bool) -> tuple[bool, Optional[str]]:
    if raw is None:
        return default, None
    if isinstance(raw, bool):
        return raw, None
    return default, f"Parameter '{name}' must be a boolean."


def _read_setup_wizard_html() -> Optional[str]:
    override = os.getenv("SITAKA_SETUP_APP_HTML", "").strip()
    if override:
        override_path = Path(override)
        if override_path.is_file():
            return override_path.read_text(encoding="utf-8")
    packaged = Path(__file__).resolve().parent / "ui" / "setup_wizard.html"
    if packaged.is_file():
        return packaged.read_text(encoding="utf-8")
    return None


def _read_provider_doc(provider_id: str) -> Optional[str]:
    assets_root = resolve_assets_root()
    doc_stem = _PROVIDER_DOC_ALIASES.get(provider_id, provider_id)
    doc_path = assets_root / "docs" / "providers" / f"{doc_stem}.md"
    if doc_path.is_file():
        return doc_path.read_text(encoding="utf-8", errors="replace")
    return None


def _read_resource_payload(uri: str) -> Optional[dict[str, Any]]:
    _refresh_env_if_changed()
    if uri == "sitaka://providers":
        rows = list_provider_statuses()
        return {"total": len(rows), "providers": rows}
    if uri == "sitaka://config/status":
        return _doctor_payload()
    prefix = "sitaka://providers/"
    if uri.startswith(prefix):
        pid = uri[len(prefix) :].strip()
        if pid in PROVIDER_SPECS_BY_ID:
            spec = PROVIDER_SPECS_BY_ID[pid]
            provider = PROVIDERS[pid]
            return {
                "spec": spec.to_dict(),
                "status": provider.status(),
                "is_configured": provider.is_configured(),
                "documentation_markdown": _read_provider_doc(pid),
            }
    return None


def _filter_and_sort_papers(
    papers: list[PaperRecord],
    *,
    year_from: Optional[int],
    year_to: Optional[int],
    open_access_only: bool,
    sort_by: str,
) -> list[PaperRecord]:
    filtered = list(papers)
    if year_from is not None:
        filtered = [p for p in filtered if p.year is not None and p.year >= year_from]
    if year_to is not None:
        filtered = [p for p in filtered if p.year is not None and p.year <= year_to]
    if open_access_only:
        filtered = [p for p in filtered if p.open_access or bool(p.pdf_url)]

    if sort_by == "citations":
        filtered.sort(key=lambda p: (p.citations is not None, p.citations or 0), reverse=True)
    elif sort_by == "year":
        filtered.sort(key=lambda p: (p.year is not None, p.year or 0), reverse=True)
    return filtered


async def _call_tool_async(
    name: str,
    arguments: dict[str, Any],
    *,
    progress: Optional[ProgressCallback] = None,
) -> dict[str, Any]:
    _refresh_env_if_changed()
    if name in ("doctor", "open_setup_wizard") or name.startswith("setup_wizard_"):
        # Fill the update cache off the event loop; the payload builders below then read it without network I/O.
        await asyncio.to_thread(check_for_update)

    if name == "list_providers":
        rows = list_provider_statuses()
        tier = arguments.get("tier")
        if tier is not None:
            if tier not in ("free", "free_key", "commercial"):
                return _tool_result({"error": "Parameter 'tier' must be 'free', 'free_key', or 'commercial'."}, is_error=True)
            rows = [r for r in rows if r["tier"] == tier]
        status_filter = arguments.get("status")
        if status_filter is not None:
            if status_filter not in ("READY", "NEEDS_EMAIL", "NEEDS_API_KEY"):
                return _tool_result(
                    {"error": "Parameter 'status' must be 'READY', 'NEEDS_EMAIL', or 'NEEDS_API_KEY'."},
                    is_error=True,
                )
            rows = [r for r in rows if r["status"] == status_filter]
        access_model = arguments.get("access_model")
        if access_model is not None:
            valid_models = {
                "free_no_key",
                "free_personal_key",
                "freemium_key",
                "institutional_email_key",
                "paid_only",
            }
            if access_model not in valid_models:
                return _tool_result(
                    {"error": f"Parameter 'access_model' must be one of {sorted(valid_models)}."},
                    is_error=True,
                )
            rows = [r for r in rows if r["access_model"] == access_model]
        return _tool_result({"total": len(rows), "providers": rows})

    if name == "doctor":
        return _tool_result(_doctor_payload())

    if name == "format_citations":
        raw_paper = arguments.get("paper")
        if not isinstance(raw_paper, dict):
            return _tool_result({"error": "Parameter 'paper' must be a JSON object."}, is_error=True)
        title = str(raw_paper.get("title") or "").strip()
        if not title:
            return _tool_result({"error": "Parameter 'paper.title' must be a non-empty string."}, is_error=True)
        raw_styles = arguments.get("styles")
        styles: Optional[list[str]] = None
        if raw_styles is not None:
            if not isinstance(raw_styles, list) or not all(isinstance(s, str) for s in raw_styles):
                return _tool_result({"error": "Parameter 'styles' must be an array of style names."}, is_error=True)
            styles = raw_styles
        record = PaperRecord.from_dict(raw_paper)
        try:
            formatted = format_all_citations(record, styles=styles)
        except ValueError as exc:
            return _tool_result({"error": str(exc)}, is_error=True)
        return _tool_result(formatted)

    if name == "search_papers":
        query = str(arguments.get("query") or "").strip()
        if not query:
            return _tool_result({"error": "Parameter 'query' must be a non-empty string."}, is_error=True)

        limit, err = _parse_int_param(arguments.get("limit"), "limit", default=5, min_val=1, max_val=50, clamp=True)
        if err or limit is None:
            return _tool_result({"error": err or "Invalid limit."}, is_error=True)

        year_from, err = _parse_int_param(arguments.get("year_from"), "year_from", min_val=1400, max_val=2100)
        if err:
            return _tool_result({"error": err}, is_error=True)
        year_to, err = _parse_int_param(arguments.get("year_to"), "year_to", min_val=1400, max_val=2100)
        if err:
            return _tool_result({"error": err}, is_error=True)
        if year_from is not None and year_to is not None and year_from > year_to:
            return _tool_result({"error": "'year_from' cannot be greater than 'year_to'."}, is_error=True)

        open_access_only, err = _parse_bool_param(arguments.get("open_access_only"), "open_access_only", default=False)
        if err:
            return _tool_result({"error": err}, is_error=True)
        compact, err = _parse_bool_param(arguments.get("compact"), "compact", default=True)
        if err:
            return _tool_result({"error": err}, is_error=True)
        include_abstracts, err = _parse_bool_param(arguments.get("include_abstracts"), "include_abstracts", default=True)
        if err:
            return _tool_result({"error": err}, is_error=True)

        sort_by = arguments.get("sort_by", "relevance")
        if sort_by not in ("relevance", "citations", "year"):
            return _tool_result(
                {"error": "Parameter 'sort_by' must be 'relevance', 'citations', or 'year'."},
                is_error=True,
            )

        raw_providers = arguments.get("providers")
        providers: Optional[list[str]] = None
        if raw_providers is not None:
            if not isinstance(raw_providers, list) or not all(isinstance(p, str) for p in raw_providers):
                return _tool_result({"error": "Parameter 'providers' must be an array of provider IDs."}, is_error=True)
            providers = [p.strip() for p in raw_providers if p.strip()] or None
            if providers:
                unknown = [p for p in providers if p not in PROVIDERS]
                if unknown:
                    return _tool_result(
                        {
                            "error": f"Unknown provider ID(s): {', '.join(unknown)}.",
                            "unknown_providers": unknown,
                            "valid_providers": sorted(PROVIDERS.keys()),
                        },
                        is_error=True,
                    )

        tier = arguments.get("tier")
        if tier is not None and tier not in ("free", "balanced", "full"):
            return _tool_result({"error": "Parameter 'tier' must be 'free', 'balanced', or 'full'."}, is_error=True)

        if progress is not None:
            await progress(0.0, 2.0, f"Querying academic providers for '{query}'...")

        papers, results = await search_all(
            query=query,
            limit_per_provider=limit,
            provider_ids=providers,
            tier_mode=tier,
        )
        total_before_filters = len(papers)
        filtered = _filter_and_sort_papers(
            papers,
            year_from=year_from,
            year_to=year_to,
            open_access_only=open_access_only,
            sort_by=sort_by,
        )

        if progress is not None:
            await progress(2.0, 2.0, f"Completed search: {len(filtered)} unique paper(s).")

        serialized_papers: list[dict[str, Any]] = []
        for paper in filtered:
            item = paper.to_dict(compact=compact)
            if not include_abstracts:
                item.pop("abstract", None)
            serialized_papers.append(item)

        return _tool_result(
            {
                "query": query,
                "total_unique": len(serialized_papers),
                "total_before_filters": total_before_filters,
                "papers": serialized_papers,
                "provider_summary": [r.to_summary_dict() for r in results],
            }
        )

    if name == "verify_doi":
        doi = str(arguments.get("doi") or "").strip()
        if not doi:
            return _tool_result({"error": "Parameter 'doi' must be a non-empty string."}, is_error=True)
        raw_title = arguments.get("expected_title")
        expected_title = str(raw_title).strip() if isinstance(raw_title, str) and raw_title.strip() else None
        raw_author = arguments.get("expected_author")
        expected_author = str(raw_author).strip() if isinstance(raw_author, str) and raw_author.strip() else None
        expected_year, err = _parse_int_param(arguments.get("expected_year"), "expected_year", min_val=1400, max_val=2100)
        if err:
            return _tool_result({"error": err}, is_error=True)
        include_citations, err = _parse_bool_param(arguments.get("include_citations"), "include_citations", default=True)
        if err:
            return _tool_result({"error": err}, is_error=True)
        verbose, err = _parse_bool_param(arguments.get("verbose"), "verbose", default=False)
        if err:
            return _tool_result({"error": err}, is_error=True)

        if progress is not None:
            await progress(0.0, 1.0, f"Verifying DOI '{doi}' across authoritative registries...")
        card = await verify_doi(
            doi=doi,
            expected_title=expected_title,
            expected_author=expected_author,
            expected_year=expected_year,
            include_citations=include_citations,
            verbose=verbose,
        )
        if progress is not None:
            await progress(1.0, 1.0, f"DOI verification complete: {card.get('status')}.")
        return _tool_result(card, is_error=bool(card.get("error")))

    if name == "resolve_identifier":
        identifier = str(arguments.get("identifier") or "").strip()
        if not identifier:
            return _tool_result({"error": "Parameter 'identifier' must be a non-empty string."}, is_error=True)
        id_type = str(arguments.get("id_type") or "auto").strip().lower()
        if id_type not in VALID_ID_TYPES:
            return _tool_result(
                {"error": f"Parameter 'id_type' must be one of {list(VALID_ID_TYPES)}."},
                is_error=True,
            )
        include_citations, err = _parse_bool_param(arguments.get("include_citations"), "include_citations", default=True)
        if err:
            return _tool_result({"error": err}, is_error=True)

        if progress is not None:
            await progress(0.0, 1.0, f"Resolving identifier '{identifier}' ({id_type})...")
        payload = await resolve_identifier(
            identifier=identifier,
            id_type=id_type,
            include_citations=include_citations,
        )
        if progress is not None:
            await progress(1.0, 1.0, f"Resolution complete (found={payload.get('found')}).")
        return _tool_result(payload, is_error=bool(payload.get("error")))

    if name == "supp_ai_lookup":
        agent = str(arguments.get("agent") or "").strip()
        if not agent:
            return _tool_result({"error": "Parameter 'agent' must be a non-empty string."}, is_error=True)
        raw_with = arguments.get("with_agent")
        with_agent = str(raw_with).strip() if isinstance(raw_with, str) and raw_with.strip() else None
        limit, err = _parse_int_param(arguments.get("limit"), "limit", default=10, min_val=1, max_val=50, clamp=True)
        if err or limit is None:
            return _tool_result({"error": err or "Invalid limit."}, is_error=True)
        online, err = _parse_bool_param(arguments.get("online"), "online", default=False)
        if err:
            return _tool_result({"error": err}, is_error=True)
        if "data_dir" in arguments and arguments.get("data_dir") is not None:
            return _tool_result(
                {"error": "Parameter 'data_dir' is not supported over MCP; configure SUPP_AI_DATA_DIR instead."},
                is_error=True,
            )

        kwargs: dict[str, Any] = {
            "agent": agent,
            "with_agent": with_agent,
            "limit": limit,
            "force_online": online,
        }
        if progress is not None:
            pair_label = f" + '{with_agent}'" if with_agent else ""
            await progress(0.0, 1.0, f"Querying SUPP.AI for '{agent}'{pair_label}...")
        try:
            payload = await query_supp_ai(**kwargs)
        except FileNotFoundError:
            return _tool_result(
                {"error": "Local SUPP_AI_DATA_DIR is unavailable or incomplete."},
                is_error=True,
            )
        if progress is not None:
            await progress(1.0, 1.0, f"SUPP.AI lookup complete (mode={payload.get('mode')}).")
        return _tool_result(payload, is_error=bool(payload.get("error")))

    if name == "journal_rank_lookup":
        for key in ("name", "issn"):
            if arguments.get(key) is not None and not isinstance(arguments[key], str):
                return _tool_result({"error": f"Parameter '{key}' must be a string."}, is_error=True)
        raw_issns = arguments.get("issns")
        if raw_issns is not None and (
            not isinstance(raw_issns, list) or not all(isinstance(i, str) for i in raw_issns)
        ):
            return _tool_result({"error": "Parameter 'issns' must be a list of ISSN strings."}, is_error=True)
        if progress is not None:
            await progress(0.0, 1.0, "Checking ranking lists and Scopus...")
        payload = await lookup_journal_rank(
            name=arguments.get("name"),
            issn=arguments.get("issn"),
            issns=raw_issns,
        )
        if progress is not None:
            await progress(1.0, 1.0, "Journal rank lookup complete.")
        return _tool_result(payload, is_error=bool(payload.get("error")))

    if name == "shamela_search":
        raw_keywords = arguments.get("keywords")
        if isinstance(raw_keywords, str):
            keywords = [raw_keywords.strip()] if raw_keywords.strip() else []
        elif isinstance(raw_keywords, list) and all(isinstance(k, str) for k in raw_keywords):
            keywords = [k.strip() for k in raw_keywords if k.strip()]
        else:
            return _tool_result(
                {"error": "Parameter 'keywords' must be a non-empty array of strings."},
                is_error=True,
            )
        if not keywords:
            return _tool_result(
                {"error": "Parameter 'keywords' must contain at least one non-empty string."},
                is_error=True,
            )

        difficulty = str(arguments.get("difficulty") or "medium").strip().lower()
        if difficulty not in VALID_DIFFICULTIES:
            return _tool_result(
                {"error": f"Parameter 'difficulty' must be one of {list(VALID_DIFFICULTIES)}."},
                is_error=True,
            )

        author_queries = arguments.get("author_queries")
        if author_queries is not None and (
            not isinstance(author_queries, list) or not all(isinstance(a, str) for a in author_queries)
        ):
            return _tool_result({"error": "Parameter 'author_queries' must be an array of strings."}, is_error=True)

        book_queries = arguments.get("book_queries")
        if book_queries is not None and (
            not isinstance(book_queries, list) or not all(isinstance(b, str) for b in book_queries)
        ):
            return _tool_result({"error": "Parameter 'book_queries' must be an array of strings."}, is_error=True)

        category_ids = arguments.get("category_ids")
        if category_ids is not None and (
            not isinstance(category_ids, list)
            or not all(isinstance(c, int) and not isinstance(c, bool) and c > 0 for c in category_ids)
        ):
            return _tool_result(
                {"error": "Parameter 'category_ids' must be an array of positive integers."},
                is_error=True,
            )

        cursor = arguments.get("cursor")
        if cursor is not None and not isinstance(cursor, str):
            return _tool_result({"error": "Parameter 'cursor' must be a string."}, is_error=True)

        if progress is not None:
            await progress(0.0, 1.0, f"Searching Maktabah al-Shamela ({difficulty})...")
        try:
            payload = await search_shamela(
                keywords,
                difficulty=difficulty,
                author_queries=author_queries,
                book_queries=book_queries,
                category_ids=category_ids,
                cursor=cursor,
            )
        except Exception as exc:  # noqa: BLE001
            return _tool_result({"error": redact_secrets(str(exc))}, is_error=True)
        if progress is not None:
            await progress(1.0, 1.0, "Maktabah al-Shamela search complete.")
        return _tool_result(payload)

    if name == "shamela_open":
        book_id, err = _parse_int_param(arguments.get("book_id"), "book_id", min_val=1)
        if err or book_id is None:
            return _tool_result({"error": err or "Parameter 'book_id' must be a positive integer."}, is_error=True)
        page_id, err = _parse_int_param(arguments.get("page_id"), "page_id", min_val=1)
        if err or page_id is None:
            return _tool_result({"error": err or "Parameter 'page_id' must be a positive integer."}, is_error=True)
        max_chars, err = _parse_int_param(arguments.get("max_chars"), "max_chars", min_val=100)
        if err:
            return _tool_result({"error": err}, is_error=True)
        cursor = arguments.get("cursor")
        if cursor is not None and not isinstance(cursor, str):
            return _tool_result({"error": "Parameter 'cursor' must be a string."}, is_error=True)

        if progress is not None:
            await progress(0.0, 1.0, f"Opening Maktabah al-Shamela book {book_id}, page {page_id}...")
        try:
            payload = await open_shamela_page(book_id, page_id, max_chars=max_chars, cursor=cursor)
        except Exception as exc:  # noqa: BLE001
            return _tool_result({"error": redact_secrets(str(exc))}, is_error=True)
        if progress is not None:
            await progress(1.0, 1.0, f"Loaded Shamela book {book_id}, page {page_id}.")
        return _tool_result(payload)

    if name == "open_setup_wizard":
        raw_stage = arguments.get("initial_stage")
        if raw_stage is not None and raw_stage not in _SETUP_WIZARD_STAGES:
            return _tool_result(
                {"error": f"Parameter 'initial_stage' must be one of {list(_SETUP_WIZARD_STAGES)}."},
                is_error=True,
            )
        state = get_wizard_state()
        if raw_stage:
            state["initial_stage"] = raw_stage
        summary_text = (
            f"Sitaka Setup Wizard ready ({state['ready_count']}/{state['total_providers']} providers ready; "
            f"tier={state['modes'].get('SITAKA_TIER_MODE', 'balanced')}; env={state['env_path']})."
        )
        return {
            "content": [{"type": "text", "text": summary_text}],
            "structuredContent": state,
            "isError": False,
        }

    if name == "setup_wizard_get_state":
        return _tool_result(get_wizard_state())

    if name == "setup_wizard_save_email":
        email = str(arguments.get("email") or "").strip()
        if not email:
            return _tool_result({"error": "Parameter 'email' must be a non-empty string."}, is_error=True)
        res = save_shared_email(email)
        if res.get("ok"):
            _refresh_env_if_changed()
            return _tool_result(res)
        return _tool_result({"error": res.get("error", "Failed to save email.")}, is_error=True)

    if name == "setup_wizard_test_key":
        var = str(arguments.get("var") or "").strip()
        value = str(arguments.get("value") or "").strip()
        use_saved = bool(arguments.get("use_saved"))
        secondary = str(arguments.get("secondary_value") or "").strip()
        res = await asyncio.to_thread(
            test_wizard_key,
            var,
            value,
            secondary_value=secondary,
            use_saved=use_saved,
            key_tester=live_test_key,
            openaire_tester=live_test_openaire_client_credentials,
        )
        if not res.get("ok"):
            return _tool_result({"error": res.get("error", "Live key test failed.")}, is_error=True)
        return _tool_result({"status": res["status"], "message": res["message"]})

    if name == "setup_wizard_save_env":
        raw_updates = arguments.get("updates")
        if not isinstance(raw_updates, dict) or not raw_updates:
            return _tool_result({"error": "Parameter 'updates' must be a non-empty object."}, is_error=True)
        cleaned_updates = {str(k): str(v) for k, v in raw_updates.items()}
        res = save_env_updates(cleaned_updates)
        if res.get("ok"):
            _refresh_env_if_changed()
            return _tool_result(res)
        return _tool_result({"error": res.get("error", "Failed to save environment updates.")}, is_error=True)

    if name == "setup_wizard_uninstall_mcp":
        targets = (arguments.get("mcps"), arguments.get("hosts"))
        if not all(isinstance(t, list) and all(isinstance(x, str) for x in t) for t in targets):
            return _tool_result({"error": "Parameters 'mcps' and 'hosts' must be arrays of strings."}, is_error=True)
        res = await asyncio.to_thread(
            preview_or_apply_uninstall_mcp,
            *targets,
            dry_run=arguments.get("dry_run") is not False,
            remove_venv=arguments.get("remove_venv") is True,
        )
        return _tool_result(res, is_error=not res.get("ok"))

    if name == "setup_wizard_mendeley_login":
        res = await asyncio.to_thread(
            run_mendeley_login_action,
            arguments.get("action"),
            arguments.get("client_id", ""),
            arguments.get("client_secret", ""),
        )
        return _tool_result(res, is_error=not res.get("ok"))

    if name in ("setup_wizard_preview_mcp", "setup_wizard_apply_mcp"):
        raw_mcps = arguments.get("mcps")
        raw_hosts = arguments.get("hosts")
        if not isinstance(raw_mcps, list) or not all(isinstance(m, str) for m in raw_mcps):
            return _tool_result({"error": "Parameter 'mcps' must be an array of strings."}, is_error=True)
        if not isinstance(raw_hosts, list) or not all(isinstance(h, str) for h in raw_hosts):
            return _tool_result({"error": "Parameter 'hosts' must be an array of strings."}, is_error=True)
        install_skills = bool(arguments.get("install_skills", False))
        include_shared_skills = bool(arguments.get("include_shared_skills", False))
        is_dry_run = name == "setup_wizard_preview_mcp"
        extra_kwargs: dict[str, Any] = {}
        if install_skills or include_shared_skills:
            extra_kwargs["install_skills"] = install_skills
            extra_kwargs["include_shared_skills"] = include_shared_skills
        res = await asyncio.to_thread(
            preview_or_apply_stage4_mcp,
            raw_mcps,
            raw_hosts,
            dry_run=is_dry_run,
            **extra_kwargs,
        )
        if res.get("ok"):
            return _tool_result(res)
        err_payload = dict(res)
        if not err_payload.get("error"):
            failed_hosts = [
                f"{r.get('host')}: {r.get('message')}"
                for r in [*(err_payload.get("results") or []), *(err_payload.get("skills_results") or [])]
                if isinstance(r, dict) and r.get("status") == "error"
            ]
            err_payload["error"] = (
                "; ".join(failed_hosts)
                if failed_hosts
                else "Stage 4 MCP operation failed."
            )
        return _tool_result(err_payload, is_error=True)

    return _tool_result({"error": f"Unknown tool: {name}"}, is_error=True)


class SitakaMCPServer:
    """Stateful async MCP JSON-RPC 2.0 stdio server with concurrency, cancellation, and progress."""

    def __init__(
        self,
        *,
        max_concurrent_requests: int = 8,
        request_timeout: float = 90.0,
    ) -> None:
        self.protocol_version: str = SUPPORTED_PROTOCOL_VERSIONS[0]
        self.log_level: str = "warning"
        self.max_concurrent_requests = max(1, max_concurrent_requests)
        self.request_timeout = request_timeout
        self._in_flight: dict[Any, asyncio.Task[Any]] = {}
        self._cancelled_ids: set[Any] = set()

    def _should_log(self, level: str) -> bool:
        return _LOG_LEVEL_RANK.get(level, 0) >= _LOG_LEVEL_RANK.get(self.log_level, 3)

    async def handle_message(
        self,
        msg: Any,
        *,
        emit_notification: Optional[Callable[[dict[str, Any]], Awaitable[None]]] = None,
    ) -> Optional[dict[str, Any]]:
        """Process one parsed JSON-RPC 2.0 request/notification asynchronously."""
        if not isinstance(msg, dict):
            return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}

        msg_id = msg.get("id")
        method = msg.get("method")
        params = msg.get("params") if isinstance(msg.get("params"), dict) else {}

        if not isinstance(method, str):
            if msg_id is None:
                return None
            return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32600, "message": "Invalid Request"}}

        if method == "notifications/cancelled" and msg_id is None:
            target_id = params.get("requestId")
            if isinstance(target_id, (str, int, float)) and not isinstance(target_id, bool):
                self._cancelled_ids.add(target_id)
                task = self._in_flight.get(target_id)
                if task is not None and not task.done():
                    task.cancel()
            return None

        if method.startswith("notifications/") and msg_id is None:
            return None

        if method == "initialize":
            req_ver = params.get("protocolVersion")
            proto = req_ver if req_ver in SUPPORTED_PROTOCOL_VERSIONS else SUPPORTED_PROTOCOL_VERSIONS[0]
            self.protocol_version = proto
            capabilities: dict[str, Any] = {
                "tools": {"listChanged": False},
                "resources": {"subscribe": False, "listChanged": False},
                "completions": {},
                "logging": {},
            }
            if not _mcp_prompts_disabled():
                capabilities["prompts"] = {"listChanged": False}
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "protocolVersion": proto,
                    "capabilities": capabilities,
                    "serverInfo": {
                        "name": "sitaka-mcp",
                        "title": "Sitaka Academic Research Suite",
                        "version": __version__,
                    },
                    "instructions": SERVER_INSTRUCTIONS,
                },
            }

        if msg_id is None:
            return None

        if method == "ping":
            return {"jsonrpc": "2.0", "id": msg_id, "result": {}}

        if method == "logging/setLevel":
            level = str(params.get("level") or "").strip().lower()
            if level not in _LOG_LEVEL_RANK:
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "error": {
                        "code": -32602,
                        "message": f"Invalid log level {level!r}. Valid levels: {', '.join(RFC5424_LOG_LEVELS)}.",
                    },
                }
            self.log_level = level
            return {"jsonrpc": "2.0", "id": msg_id, "result": {}}

        if method == "resources/list":
            return {"jsonrpc": "2.0", "id": msg_id, "result": {"resources": STATIC_RESOURCES}}

        if method == "resources/templates/list":
            return {"jsonrpc": "2.0", "id": msg_id, "result": {"resourceTemplates": RESOURCE_TEMPLATES}}

        if method == "resources/read":
            uri = str(params.get("uri") or "").strip()
            if not uri:
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "error": {"code": -32602, "message": "Missing required parameter 'uri'."},
                }
            if uri == SETUP_WIZARD_APP_URI:
                html = _read_setup_wizard_html()
                if not html:
                    return {
                        "jsonrpc": "2.0",
                        "id": msg_id,
                        "error": {"code": -32002, "message": f"UI resource bundle not found: {uri}", "data": {"uri": uri}},
                    }
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "contents": [
                            {
                                "uri": uri,
                                "mimeType": SETUP_WIZARD_APP_MIME,
                                "text": html,
                                "_meta": {"ui": {"prefersBorder": False}},
                            }
                        ]
                    },
                }
            if uri == "sitaka://config/status":
                await asyncio.to_thread(check_for_update)
            payload = _read_resource_payload(uri)
            if payload is None:
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "error": {"code": -32002, "message": f"Resource not found: {uri}", "data": {"uri": uri}},
                }
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "contents": [
                        {
                            "uri": uri,
                            "mimeType": "application/json",
                            "text": json.dumps(payload, indent=2, ensure_ascii=False),
                        }
                    ]
                },
            }

        if method == "prompts/list":
            if _mcp_prompts_disabled():
                return {"jsonrpc": "2.0", "id": msg_id, "result": {"prompts": []}}
            return {"jsonrpc": "2.0", "id": msg_id, "result": {"prompts": PROMPT_DEFINITIONS}}

        if method == "prompts/get":
            if _mcp_prompts_disabled():
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "error": {
                        "code": -32601,
                        "message": "Method not found: MCP prompts are disabled via SITAKA_DISABLE_MCP_PROMPTS.",
                    },
                }
            prompt_name = str(params.get("name") or "").strip()
            raw_prompt_args = params.get("arguments")
            if raw_prompt_args is not None and not isinstance(raw_prompt_args, dict):
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "error": {"code": -32602, "message": "Parameter 'arguments' must be an object."},
                }
            prompt_res, prompt_err = get_prompt_messages(prompt_name, raw_prompt_args)
            if prompt_err is not None:
                code, message = prompt_err
                return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}
            return {"jsonrpc": "2.0", "id": msg_id, "result": prompt_res}

        if method == "completion/complete":
            comp_res, comp_err = complete_argument(
                params.get("ref"),
                params.get("argument"),
                params.get("context") if isinstance(params.get("context"), dict) else None,
            )
            if comp_err is not None:
                code, message = comp_err
                return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}
            return {"jsonrpc": "2.0", "id": msg_id, "result": comp_res}

        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOL_DEFINITIONS}}

        if method == "tools/call":
            tool_name = str(params.get("name") or "")
            raw_args = params.get("arguments")
            args = raw_args if isinstance(raw_args, dict) else {}
            meta = params.get("_meta") if isinstance(params.get("_meta"), dict) else {}
            progress_token = meta.get("progressToken")

            async def _emit_progress(current: float, total: Optional[float], message: Optional[str]) -> None:
                if emit_notification is None or progress_token is None:
                    return
                p_params: dict[str, Any] = {"progressToken": progress_token, "progress": current}
                if total is not None:
                    p_params["total"] = total
                if message:
                    p_params["message"] = message
                await emit_notification({"jsonrpc": "2.0", "method": "notifications/progress", "params": p_params})

            async def _emit_log(level: str, data: Any) -> None:
                if emit_notification is None or not self._should_log(level):
                    return
                await emit_notification(
                    {
                        "jsonrpc": "2.0",
                        "method": "notifications/message",
                        "params": {"level": level, "logger": "sitaka-mcp", "data": data},
                    }
                )

            try:
                result = await asyncio.wait_for(
                    _call_tool_async(
                        tool_name,
                        args,
                        progress=_emit_progress if progress_token is not None else None,
                    ),
                    timeout=self.request_timeout,
                )
            except asyncio.TimeoutError:
                await _emit_log("error", {"tool": tool_name, "error": "timeout", "timeout_seconds": self.request_timeout})
                result = _tool_result(
                    {"error": f"Tool '{tool_name}' timed out after {self.request_timeout:g}s."},
                    is_error=True,
                )
            except asyncio.CancelledError:
                await _emit_log("notice", {"tool": tool_name, "event": "cancelled", "request_id": msg_id})
                raise
            except Exception as exc:  # noqa: BLE001
                safe_err = redact_secrets(f"{type(exc).__name__}: {exc}")
                await _emit_log("error", {"tool": tool_name, "error": safe_err})
                result = _tool_result({"error": safe_err}, is_error=True)

            return {"jsonrpc": "2.0", "id": msg_id, "result": result}

        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }

    async def serve_stdio_async(
        self,
        in_stream: TextIO,
        out_stream: TextIO,
        *,
        isolate_stdout: bool = True,
    ) -> int:
        """Serve newline-delimited JSON-RPC 2.0 MCP messages concurrently until EOF."""
        write_lock = asyncio.Lock()
        semaphore = asyncio.Semaphore(self.max_concurrent_requests)
        active_tasks: set[asyncio.Task[Any]] = set()

        async def _write_json(payload: dict[str, Any]) -> None:
            line = json.dumps(payload, ensure_ascii=False) + "\n"
            async with write_lock:
                out_stream.write(line)
                out_stream.flush()

        async def _dispatch_request(parsed: dict[str, Any], req_id: Any) -> None:
            try:
                async with semaphore:
                    resp = await self.handle_message(parsed, emit_notification=_write_json)
                if resp is not None and req_id not in self._cancelled_ids:
                    await _write_json(resp)
            except asyncio.CancelledError:
                return
            finally:
                self._in_flight.pop(req_id, None)
                self._cancelled_ids.discard(req_id)

        cm: Any = contextlib.redirect_stdout(sys.stderr) if isolate_stdout else contextlib.nullcontext()
        with cm:
            try:
                while True:
                    raw_line = await asyncio.to_thread(in_stream.readline)
                    if not raw_line:
                        break
                    line = raw_line.strip()
                    if not line:
                        continue
                    try:
                        parsed = json.loads(line)
                    except json.JSONDecodeError as exc:
                        await _write_json(
                            {
                                "jsonrpc": "2.0",
                                "id": None,
                                "error": {"code": -32700, "message": f"Parse error: {exc}"},
                            }
                        )
                        continue

                    if not isinstance(parsed, dict):
                        resp = await self.handle_message(parsed, emit_notification=_write_json)
                        if resp is not None:
                            await _write_json(resp)
                        continue

                    method = parsed.get("method")
                    req_id = parsed.get("id")
                    if req_id is not None and (not isinstance(req_id, (str, int, float)) or isinstance(req_id, bool)):
                        await _write_json(
                            {
                                "jsonrpc": "2.0",
                                "id": None,
                                "error": {"code": -32600, "message": "Invalid Request: 'id' must be a string, number, or null."},
                            }
                        )
                        continue

                    # Control messages & notifications execute immediately on the loop so cancellation works.
                    if req_id is None or method in (
                        "initialize",
                        "ping",
                        "logging/setLevel",
                        "tools/list",
                        "resources/list",
                        "resources/templates/list",
                        "prompts/list",
                        "prompts/get",
                        "completion/complete",
                    ):
                        resp = await self.handle_message(parsed, emit_notification=_write_json)
                        if resp is not None:
                            await _write_json(resp)
                        continue

                    if req_id in self._in_flight and not self._in_flight[req_id].done():
                        await _write_json(
                            {
                                "jsonrpc": "2.0",
                                "id": req_id,
                                "error": {
                                    "code": -32600,
                                    "message": f"Invalid Request: duplicate in-flight request id {req_id!r}.",
                                },
                            }
                        )
                        continue

                    task = asyncio.create_task(_dispatch_request(parsed, req_id))
                    self._in_flight[req_id] = task
                    active_tasks.add(task)
                    task.add_done_callback(active_tasks.discard)
            finally:
                if active_tasks:
                    await asyncio.gather(*list(active_tasks), return_exceptions=True)
        return 0


def handle_jsonrpc_message(msg: Any) -> dict[str, Any] | None:
    """Process one parsed JSON-RPC 2.0 request/notification synchronously (compat wrapper)."""
    server = SitakaMCPServer()
    return asyncio.run(server.handle_message(msg))


async def serve_stdio_async(
    in_stream: TextIO,
    out_stream: TextIO,
    *,
    server: Optional[SitakaMCPServer] = None,
    isolate_stdout: bool = True,
) -> int:
    """Run the async Sitaka MCP stdio server on the provided streams."""
    srv = server or SitakaMCPServer()
    return await srv.serve_stdio_async(in_stream, out_stream, isolate_stdout=isolate_stdout)


def serve_stdio(in_stream: TextIO, out_stream: TextIO) -> int:
    """Serve newline-delimited JSON-RPC 2.0 MCP messages until EOF."""
    return asyncio.run(serve_stdio_async(in_stream, out_stream))


def run_mcp_stdio_server() -> int:
    """Configure UTF-8 stdio streams and run the Sitaka MCP server."""
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8")
            except Exception:  # noqa: BLE001
                pass
    return serve_stdio(sys.stdin, sys.stdout)
