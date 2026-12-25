#!/usr/bin/env python3
"""Interactive 4-Stage Setup Wizard & MCP Auto-Setup for Sitaka Academic Research Suite.

Features:
- Zero external dependencies (works on any Python 3.10+)
- Progressive .env sync & save after every stage (Ctrl+C safe)
- 3-state live API key validation ('valid' / 'invalid' / 'unverified')
- Reconfigure mode (--reconfigure) with secret masking
- Automated MCP server installation & safe atomic merge (Antigravity, Hermes, Claude Code, Codex, Cursor, Windsurf, Gemini CLI, OpenCode, GitHub Copilot)
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import shutil
import subprocess
import sys
import urllib.request  # noqa: F401 - re-exported for backwards-compatible test monkeypatching
import webbrowser
from pathlib import Path
from typing import Optional

from . import setup_core
from .config import (
    PROVIDER_SPECS,
    PROVIDER_SPECS_BY_ID,
    get_env,
    get_mode,
    is_valid_env_value,
    load_env,
    parse_dotenv_line,
    redact_secrets,
)
from .setup_core import (
    ACCESS_MODEL_LABELS,
    HOST_CONFIG_TARGETS,
    KEY_SIGNUP_URLS,
    LOGIN_HINTS,
    MCP_TEMPLATE_FILES,
    OPTIONAL_UPGRADE_VARS,
    PACKAGE_FREE_KEY_PROVIDERS,
    PACKAGE_FREEMIUM_PROVIDERS,
    PACKAGE_INSTITUTIONAL_PROVIDERS,
    PACKAGE_PAID_PROVIDERS,
    PUBMED_MCP_REPO,
    SHARED_EMAIL_VARS,
    PingStatus,
    _build_mcp_payloads,
    _format_access_label,
    _is_valid_email,
    _load_mcp_template_entry,
    _redact_preview_value,
    _resolve_sitaka_python,
    _sanitize_error_text,
    _substitute_placeholders,
    default_env_path,
    format_env_value,
    get_line_env_value,
    install_mendeley_mcp,
    install_pubmed_mcp,
    list_provider_statuses,
    live_test_key,
    live_test_openaire_client_credentials,
    mask_secret,
    resolve_assets_root,
    safe_merge_mcp_config,
    save_env_lines,
    set_env_var,
    summarize_provider_categories,
    sync_env_template,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def _resolve_example_env() -> Path:
    local_example = REPO_ROOT / ".env.example"
    if local_example.is_file():
        return local_example
    return resolve_assets_root() / ".env.example"

__all__ = [
    "ACCESS_MODEL_LABELS",
    "HOST_CONFIG_TARGETS",
    "KEY_SIGNUP_URLS",
    "LOGIN_HINTS",
    "MCP_TEMPLATE_FILES",
    "OPTIONAL_UPGRADE_VARS",
    "PACKAGE_FREE_KEY_PROVIDERS",
    "PACKAGE_FREEMIUM_PROVIDERS",
    "PACKAGE_INSTITUTIONAL_PROVIDERS",
    "PACKAGE_PAID_PROVIDERS",
    "PROVIDER_SPECS",
    "PROVIDER_SPECS_BY_ID",
    "PUBMED_MCP_REPO",
    "SHARED_EMAIL_VARS",
    "PingStatus",
    "_build_mcp_payloads",
    "_format_access_label",
    "_is_valid_email",
    "_load_mcp_template_entry",
    "_parse_mcp_selection",
    "_parse_platforms",
    "_redact_preview_value",
    "_resolve_sitaka_python",
    "_sanitize_error_text",
    "_substitute_placeholders",
    "format_env_value",
    "get_env",
    "get_line_env_value",
    "get_mode",
    "install_pubmed_mcp",
    "is_valid_env_value",
    "list_provider_statuses",
    "live_test_key",
    "live_test_openaire_client_credentials",
    "load_env",
    "mask_secret",
    "parse_dotenv_line",
    "safe_merge_mcp_config",
    "save_env_lines",
    "set_env_var",
    "summarize_provider_categories",
    "sync_env_template",
]


def print_status_table() -> None:
    rows = list_provider_statuses()
    groups = summarize_provider_categories()
    total = len(rows)
    print(f"\n=== SITAKA ACADEMIC RESEARCH SUITE — {total}-PROVIDER STATUS ===")
    print(f"{'#':>2}  {'Provider':<26} {'Access Model':<22} {'Status':<14} {'Env Variable(s)'}")
    print("-" * 100)
    for idx, r in enumerate(rows, start=1):
        env_str = ", ".join(r["env_vars"]) if r["env_vars"] else "-"
        access_str = _format_access_label(r)
        print(f"{idx:>2}. {r['name']:<26} {access_str:<22} {r['status']:<14} {env_str}")
    ready = sum(1 for r in rows if r["status"] == "READY")
    print("-" * 100)
    print(f"Ready: {ready}/{total} providers.")
    print(
        f"Breakdown: Free (No Key)={len(groups['free_no_key'])} | "
        f"Free Key={len(groups['free_personal_key'])} | "
        f"Freemium={len(groups['freemium_key'])} | "
        f"Inst. Email={len(groups['institutional_email_key'])} | "
        f"Paid Only={len(groups['paid_only'])} | "
        f"With Paid Branches={len(groups['with_paid_branches'])}\n"
    )


def _read_input(prompt: str) -> str:
    """Read interactive input and strip whitespace plus any leading BOM from piped Windows input."""
    return input(prompt).lstrip("\ufeff").strip()


def _prompt_single_credential(
    lines: list[str],
    var: str,
    title: str,
    tier: str,
    default_signup_url: str,
    reconfigure: bool,
) -> list[str]:
    current = get_line_env_value(lines, var)
    has_valid = is_valid_env_value(current)
    if has_valid and not reconfigure:
        print(f"[OK] {title} ({var}) is already configured.")
        return lines

    signup_url = KEY_SIGNUP_URLS.get(var, default_signup_url)
    print(f"\n-> {title} [{tier}]")
    if hint := LOGIN_HINTS.get(var):
        print(f"   Guide   : {hint}")
    print(f"   Link    : {signup_url}")
    if has_valid and reconfigure:
        print(f"   Current : {mask_secret(current)} (press Enter to keep)")

    while True:
        val = _read_input(f"   Enter {var} ('o'=open browser, Enter=skip): ")
        if val.lower() == "o":
            opened = webbrowser.open(signup_url)
            if opened:
                print(f"   [Browser opened] {signup_url}")
            else:
                print(f"   [Failed to open browser] Please open manually: {signup_url}")
            continue
        if not val:
            return lines
        if not is_valid_env_value(val):
            print("   [INVALID] Value still looks like a placeholder. Enter a real key.")
            continue

        while True:
            status, msg = live_test_key(var, val)
            print(f"   [{status.upper()}] {msg}")
            if status == "valid":
                return set_env_var(lines, var, val)

            decision_raw = _read_input("   Options: [r] retry / [s] save anyway / [Enter] skip: ")
            decision = decision_raw.lower()
            if decision == "r":
                break
            if decision == "s":
                return set_env_var(lines, var, val)
            if len(decision_raw) > 8 and is_valid_env_value(decision_raw):
                val = decision_raw
                print("   [INFO] Detected newly pasted key — re-testing...")
                continue
            print(f"   [SKIPPED] {var} was not saved.")
            return lines


def run_stage_1_email(lines: list[str], env_path: Path, reconfigure: bool) -> list[str]:
    print("\n=== STAGE 1/4: SHARED POLITE-POOL EMAIL ===")
    print("Info: 15 free providers work immediately without any key/email (including OpenAlex anonymous, DataCite, PLOS, PMC OA, OpenCitations, S2 public, PubMed, Zenodo).")
    print("      Providing 1 email activates Unpaywall + Crossref Polite Pool + NCBI = 18/25 providers!")

    existing_emails = {var: get_line_env_value(lines, var) for var in SHARED_EMAIL_VARS}
    all_valid = all(_is_valid_email(v) for v in existing_emails.values())
    if all_valid and not reconfigure:
        sample = next(iter(existing_emails.values()))
        print(f"[OK] Shared email is already set ({sample}) for {', '.join(SHARED_EMAIL_VARS)}.")
        return lines

    current_any = next((v for v in existing_emails.values() if _is_valid_email(v)), "")
    if current_any:
        print(f"   Current email: {current_any} (press Enter to keep/backfill all {len(SHARED_EMAIL_VARS)} vars)")

    while True:
        email = _read_input("   Enter 1 academic/active email (Enter=keep/skip): ")
        if not email:
            if current_any:
                for var in SHARED_EMAIL_VARS:
                    if not _is_valid_email(existing_emails.get(var, "")):
                        lines = set_env_var(lines, var, current_any)
            break
        status, msg = live_test_key("CROSSREF_EMAIL", email)
        if status != "valid":
            print(f"   [INVALID] {msg}")
            continue
        for var in SHARED_EMAIL_VARS:
            lines = set_env_var(lines, var, email)
        print(f"   [VALID] Applied email '{email}' to: {', '.join(SHARED_EMAIL_VARS)}")
        break

    save_env_lines(env_path, lines)
    return lines


def run_stage_2_packages(lines: list[str], env_path: Path, reconfigure: bool) -> list[str]:
    groups = summarize_provider_categories()
    free_key_names = ", ".join(s.name for s in groups["free_personal_key"])
    freemium_names = ", ".join(s.name for s in groups["freemium_key"])
    inst_names = ", ".join(s.name for s in groups["institutional_priority"])
    paid_names = ", ".join(s.name for s in groups["paid_only"])
    paid_branch_names = ", ".join(s.name for s in groups["with_paid_branches"])

    print("\n=== STAGE 2/4: TIER MODE & API KEY PACKAGES ===")
    print("Provider Recommendations by Access Type:")
    print(f"  - Free (No Key)      ({len(groups['free_no_key'])}): Ready out of the box (email activates Unpaywall + Crossref Polite Pool)")
    print(f"  - Free Personal Key  ({len(groups['free_personal_key'])}): {free_key_names} (5,000 req/day free)")
    print(f"  - Freemium           ({len(groups['freemium_key'])}): {freemium_names} (free tier + optional paid upgrade)")
    print(f"  - Institutional      ({len(groups['institutional_priority'])}): {inst_names} (org email required/prioritized)")
    print(f"  - Paid Only          ({len(groups['paid_only'])}): {paid_names} (Clarivate license; Starter 50/day Free Trial)")
    print(f"  - With Paid Branches ({len(groups['with_paid_branches'])}): {paid_branch_names} (configured in Stage 3)")
    print("")
    print("  [1] Free No Signup           (18 providers — 'free' mode, zero API keys)")
    print("  [2] + Free Key & Freemium*   (21 providers — 'balanced' mode, +NASA ADS/SciX [Free Key], CORE & Scopus Dev [Freemium] — Recommended)")
    print("  [3] + All Freemium           (23 providers — 'full' mode, +Springer Nature Basic 500/day & Google Scholar SerpAPI 250/mo)")
    print("  [4] + Institutional          (24 providers — 'full' mode, +IEEE Xplore & S2 Dedicated 1 RPS Key [Org Email Priority])")
    print("  [5] + Full Paid & Commercial (25 providers — 'full' mode, +Web of Science Clarivate; paid branches continue in Stage 3)")
    print("  [6] Custom                   (select providers one by one; auto-sets 'full' if paid/commercial selected)")
    pkg = _read_input("Package choice [1-6] (default: 2): ") or "2"

    selected_ids: list[str] = []
    if pkg == "1":
        lines = set_env_var(lines, "SITAKA_TIER_MODE", "free")
        print("  Package [1] selected — SITAKA_TIER_MODE=free (18 free providers active).")
    elif pkg == "2":
        lines = set_env_var(lines, "SITAKA_TIER_MODE", "balanced")
        selected_ids = list(PACKAGE_FREE_KEY_PROVIDERS)
    elif pkg == "3":
        lines = set_env_var(lines, "SITAKA_TIER_MODE", "full")
        selected_ids = list(PACKAGE_FREE_KEY_PROVIDERS + PACKAGE_FREEMIUM_PROVIDERS)
    elif pkg == "4":
        lines = set_env_var(lines, "SITAKA_TIER_MODE", "full")
        print("  [NOTE] IEEE Xplore requires an institutional email; S2 Dedicated Key prioritizes institutions (S2 public pool remains free without a key).")
        selected_ids = list(
            PACKAGE_FREE_KEY_PROVIDERS + PACKAGE_FREEMIUM_PROVIDERS + PACKAGE_INSTITUTIONAL_PROVIDERS
        )
    elif pkg == "5":
        lines = set_env_var(lines, "SITAKA_TIER_MODE", "full")
        print("  [NOTE] Includes Web of Science (requires paid Clarivate license; Starter 50/day trial also supported) & institutional-email providers.")
        print("  [PAID BRANCHES] Optional paid/commercial upgrades (OpenAlex Pay-as-you-go, Crossref Metadata Plus, Scopus COMPLETE / SCOPUS_INSTTOKEN, Springer/WoS modes) will be configured next in Stage 3.")
        selected_ids = list(
            PACKAGE_FREE_KEY_PROVIDERS
            + PACKAGE_FREEMIUM_PROVIDERS
            + PACKAGE_INSTITUTIONAL_PROVIDERS
            + PACKAGE_PAID_PROVIDERS
        )
    elif pkg == "6":
        all_keyed = (
            PACKAGE_FREE_KEY_PROVIDERS
            + PACKAGE_FREEMIUM_PROVIDERS
            + PACKAGE_INSTITUTIONAL_PROVIDERS
            + PACKAGE_PAID_PROVIDERS
        )
        print("\nSelect providers to configure:")
        for idx, pid in enumerate(all_keyed, start=1):
            spec = PROVIDER_SPECS_BY_ID[pid]
            inst_note = " [INSTITUTIONAL EMAIL]" if spec.requires_institutional_email else ""
            paid_note = " [PAID]" if spec.access_model == "paid_only" else (" [+PAID BRANCH]" if spec.paid_branches else "")
            print(f"  {idx}. {spec.name} ({', '.join(spec.env_vars)}) [{spec.access_model}]{inst_note}{paid_note}")
        raw_pick = _read_input("Enter comma-separated numbers (e.g., 1,2 or Enter=skip): ")
        for tok in raw_pick.replace(" ", ",").split(","):
            if tok.isdigit():
                i = int(tok)
                if 1 <= i <= len(all_keyed):
                    pid = all_keyed[i - 1]
                    if pid not in selected_ids:
                        selected_ids.append(pid)
        needs_full = any(
            PROVIDER_SPECS_BY_ID[pid].tier == "commercial"
            or PROVIDER_SPECS_BY_ID[pid].access_model == "paid_only"
            for pid in selected_ids
        )
        custom_tier = "full" if needs_full else "balanced"
        lines = set_env_var(lines, "SITAKA_TIER_MODE", custom_tier)
        print(f"  Package [6] Custom — SITAKA_TIER_MODE={custom_tier}.")
    else:
        print(f"  Unknown choice '{pkg}'; defaulting to package [2] (SITAKA_TIER_MODE=balanced).")
        lines = set_env_var(lines, "SITAKA_TIER_MODE", "balanced")
        selected_ids = list(PACKAGE_FREE_KEY_PROVIDERS)

    if selected_ids:
        print("\nTip: enter 'o' to open the signup URL in your browser, or press Enter to skip.")
        for pid in selected_ids:
            spec = PROVIDER_SPECS_BY_ID[pid]
            for var in spec.env_vars:
                lines = _prompt_single_credential(
                    lines=lines,
                    var=var,
                    title=spec.name,
                    tier=spec.tier,
                    default_signup_url=spec.signup_url,
                    reconfigure=reconfigure,
                )
                save_env_lines(env_path, lines)

    save_env_lines(env_path, lines)
    return lines


def _prompt_openaire_mode(lines: list[str], env_path: Path, reconfigure: bool) -> list[str]:
    """Prompt optional OpenAIRE Graph v2 auth choice (60/hr free vs 7,200/hr authenticated)."""
    oa_id = get_line_env_value(lines, "OPENAIRE_CLIENT_ID")
    oa_sec = get_line_env_value(lines, "OPENAIRE_CLIENT_SECRET")
    oa_ref = get_line_env_value(lines, "OPENAIRE_REFRESH_TOKEN")
    oa_acc = get_line_env_value(lines, "OPENAIRE_ACCESS_TOKEN")
    if is_valid_env_value(oa_id) and is_valid_env_value(oa_sec):
        curr_oa = "Registered Service Basic (7,200 req/hr)"
    elif is_valid_env_value(oa_ref):
        curr_oa = "Personal Refresh Token (7,200 req/hr)"
    elif is_valid_env_value(oa_acc):
        curr_oa = "Personal Access Token (7,200 req/hr)"
    else:
        curr_oa = "Free without token (60 req/hr)"

    print(f"\n-> OpenAIRE Graph v2 Mode (current: {curr_oa})")
    print("   [1] Free No Signup           (60 req/hr — works immediately)")
    print("   [2] Registered Service Basic (7,200 req/hr — OPENAIRE_CLIENT_ID + OPENAIRE_CLIENT_SECRET, long-lived)")
    print("   [3] Personal Refresh Token   (7,200 req/hr — valid 1 month, OPENAIRE_REFRESH_TOKEN)")
    print("   [4] Personal Access Token    (7,200 req/hr — valid 1 hour, OPENAIRE_ACCESS_TOKEN)")
    pick = _read_input("   Choice [1-4] (Enter=keep): ")
    if pick == "1":
        for var in ("OPENAIRE_CLIENT_ID", "OPENAIRE_CLIENT_SECRET", "OPENAIRE_REFRESH_TOKEN", "OPENAIRE_ACCESS_TOKEN"):
            if is_valid_env_value(get_line_env_value(lines, var)):
                lines = set_env_var(lines, var, "")
        print("   [OK] OpenAIRE set to free keyless mode (60 req/hr).")
    elif pick == "2":
        cid = _read_input("   Enter OPENAIRE_CLIENT_ID ('o'=open browser, Enter=cancel): ")
        if cid.lower() == "o":
            webbrowser.open(KEY_SIGNUP_URLS["OPENAIRE_CLIENT_ID"])
            cid = _read_input("   Enter OPENAIRE_CLIENT_ID (Enter=cancel): ")
        csec = _read_input("   Enter OPENAIRE_CLIENT_SECRET (Enter=cancel): ") if cid else ""
        if is_valid_env_value(cid) and is_valid_env_value(csec):
            status, msg = live_test_openaire_client_credentials(cid, csec)
            print(f"   [{status.upper()}] {msg}")
            if status == "valid" or _read_input("   Save anyway? [s] save / [Enter] skip: ").lower() == "s":
                lines = set_env_var(lines, "OPENAIRE_CLIENT_ID", cid)
                lines = set_env_var(lines, "OPENAIRE_CLIENT_SECRET", csec)
    elif pick == "3":
        oa_spec = PROVIDER_SPECS_BY_ID["openaire"]
        lines = _prompt_single_credential(
            lines=lines,
            var="OPENAIRE_REFRESH_TOKEN",
            title="OpenAIRE Refresh Token (1 month, 7,200 req/hr)",
            tier=oa_spec.tier,
            default_signup_url=KEY_SIGNUP_URLS["OPENAIRE_REFRESH_TOKEN"],
            reconfigure=reconfigure,
        )
    elif pick == "4":
        oa_spec = PROVIDER_SPECS_BY_ID["openaire"]
        lines = _prompt_single_credential(
            lines=lines,
            var="OPENAIRE_ACCESS_TOKEN",
            title="OpenAIRE Personal Access Token (1 hour, 7,200 req/hr)",
            tier=oa_spec.tier,
            default_signup_url=KEY_SIGNUP_URLS["OPENAIRE_ACCESS_TOKEN"],
            reconfigure=reconfigure,
        )
    save_env_lines(env_path, lines)
    return lines


def run_stage_3_branches_and_upgrades(lines: list[str], env_path: Path, reconfigure: bool) -> list[str]:
    print("\n=== STAGE 3/4: API BRANCHES & OPTIONAL UPGRADES ===")

    curr_oa_key = get_line_env_value(lines, "OPENALEX_API_KEY")
    oa_status = f"Active key ({mask_secret(curr_oa_key)})" if is_valid_env_value(curr_oa_key) else "Anonymous ($0.10/day)"
    print(f"\n-> OpenAlex Access Mode (current: {oa_status})")
    print("   [1] Free Anonymous       ($0.10/day, ~100 searches/day, no signup)")
    print("   [2] Free API Key         ($1.00/day, 10x budget, free signup without credit card — recommended)")
    print("   [3] Paid / Pay-as-you-go (already have a paid key)")
    oa_pick = _read_input("   Choice [1-3] (Enter=keep): ")
    if oa_pick == "1":
        if is_valid_env_value(curr_oa_key):
            lines = set_env_var(lines, "OPENALEX_API_KEY", "")
        print("   [OK] OpenAlex set to Anonymous mode ($0.10/day).")
    elif oa_pick in ("2", "3"):
        oa_spec = PROVIDER_SPECS_BY_ID["openalex"]
        lines = _prompt_single_credential(
            lines=lines,
            var="OPENALEX_API_KEY",
            title="OpenAlex (Paid / Pay-as-you-go)" if oa_pick == "3" else "OpenAlex (Free API Key)",
            tier=oa_spec.tier,
            default_signup_url=oa_spec.signup_url,
            reconfigure=reconfigure,
        )
        save_env_lines(env_path, lines)

    curr_crossref = get_line_env_value(lines, "CROSSREF_MODE") or "auto"
    print(f"\n-> Crossref Access Mode (current: {curr_crossref})")
    print("   [1] Polite Pool   (free via email — recommended for standard research)")
    print("   [2] Metadata Plus (PAID — production SLA & higher rate limits, requires CROSSREF_PLUS_API_KEY)")
    print("   [3] Auto          (use Metadata Plus if key is set, else Polite Pool)")
    pick = _read_input("   Choice [1-3] (Enter=keep): ")
    if pick == "1":
        lines = set_env_var(lines, "CROSSREF_MODE", "polite")
    elif pick == "2":
        cr_spec = PROVIDER_SPECS_BY_ID["crossref"]
        lines = _prompt_single_credential(
            lines=lines,
            var="CROSSREF_PLUS_API_KEY",
            title="Crossref Metadata Plus (Paid)",
            tier="commercial",
            default_signup_url=cr_spec.signup_url,
            reconfigure=reconfigure,
        )
        if is_valid_env_value(get_line_env_value(lines, "CROSSREF_PLUS_API_KEY")):
            lines = set_env_var(lines, "CROSSREF_MODE", "plus")
        else:
            print("   [WARNING] CROSSREF_PLUS_API_KEY is not set; falling back to CROSSREF_MODE='auto' (free Polite Pool).")
            lines = set_env_var(lines, "CROSSREF_MODE", "auto")
        save_env_lines(env_path, lines)
    elif pick == "3":
        lines = set_env_var(lines, "CROSSREF_MODE", "auto")

    curr_s2 = get_line_env_value(lines, "SEMANTIC_SCHOLAR_MODE") or "auto"
    print(f"\n-> Semantic Scholar Mode (current: {curr_s2})")
    print("   [1] auto   (default — use 1 RPS key if set, else free public pool)")
    print("   [2] public (force free public pool without key/institutional email)")
    print("   [3] key    (require SEMANTIC_SCHOLAR_API_KEY for dedicated 1 RPS quota)")
    pick = _read_input("   Choice [1-3] (Enter=keep): ")
    if pick == "1":
        lines = set_env_var(lines, "SEMANTIC_SCHOLAR_MODE", "auto")
    elif pick == "2":
        lines = set_env_var(lines, "SEMANTIC_SCHOLAR_MODE", "public")
    elif pick == "3":
        if not is_valid_env_value(get_line_env_value(lines, "SEMANTIC_SCHOLAR_API_KEY")):
            s2_spec = PROVIDER_SPECS_BY_ID["semantic_scholar"]
            lines = _prompt_single_credential(
                lines=lines,
                var="SEMANTIC_SCHOLAR_API_KEY",
                title="Semantic Scholar Dedicated Key (1 RPS)",
                tier=s2_spec.tier,
                default_signup_url=s2_spec.signup_url,
                reconfigure=reconfigure,
            )
        if is_valid_env_value(get_line_env_value(lines, "SEMANTIC_SCHOLAR_API_KEY")):
            lines = set_env_var(lines, "SEMANTIC_SCHOLAR_MODE", "key")
        else:
            print("   [WARNING] SEMANTIC_SCHOLAR_API_KEY is not set; falling back to SEMANTIC_SCHOLAR_MODE='auto' (free public pool).")
            lines = set_env_var(lines, "SEMANTIC_SCHOLAR_MODE", "auto")
        save_env_lines(env_path, lines)

    if is_valid_env_value(get_line_env_value(lines, "SPRINGER_API_KEY")):
        curr_springer = get_line_env_value(lines, "SPRINGER_API_MODE") or "meta"
        print(f"\n-> Springer Nature API Mode (current: {curr_springer})")
        print("   [1] meta       (default — Metadata API v2, all articles/books/protocols; Basic Plan 500/day)")
        print("   [2] openaccess (Open Access API, OA content + PDF links; Basic Plan 500/day)")
        pick = _read_input("   Choice [1-2] (Enter=keep): ")
        if pick == "1":
            lines = set_env_var(lines, "SPRINGER_API_MODE", "meta")
        elif pick == "2":
            lines = set_env_var(lines, "SPRINGER_API_MODE", "openaccess")

    if is_valid_env_value(get_line_env_value(lines, "NASA_ADS_API_KEY")):
        curr_ads = get_line_env_value(lines, "NASA_ADS_BASE_URL") or "https://api.scixplorer.org/v1/search/query"
        print(f"\n-> NASA ADS / SciX Endpoint (current: {curr_ads})")
        print("   [1] scixplorer (default — https://api.scixplorer.org/v1/search/query, stable SSL)")
        print("   [2] adsabs     (legacy mirror — https://api.adsabs.harvard.edu/v1/search/query)")
        pick = _read_input("   Choice [1-2] (Enter=keep): ")
        if pick == "1":
            lines = set_env_var(lines, "NASA_ADS_BASE_URL", "https://api.scixplorer.org/v1/search/query")
        elif pick == "2":
            lines = set_env_var(lines, "NASA_ADS_BASE_URL", "adsabs")

    curr_core = get_line_env_value(lines, "CORE_API_ENDPOINT") or "works"
    print(f"\n-> CORE API v3 Endpoint (current: {curr_core})")
    print("   [1] works   (default — /v3/search/works/, deduplicated works & citationCount)")
    print("   [2] outputs (raw repository outputs — /v3/search/outputs/)")
    pick = _read_input("   Choice [1-2] (Enter=keep): ")
    if pick == "1":
        lines = set_env_var(lines, "CORE_API_ENDPOINT", "works")
    elif pick == "2":
        lines = set_env_var(lines, "CORE_API_ENDPOINT", "outputs")

    if is_valid_env_value(get_line_env_value(lines, "WOS_API_KEY")):
        curr_wos = get_line_env_value(lines, "WOS_API_MODE") or "expanded"
        print(f"\n-> Web of Science API Mode (current: {curr_wos})")
        print("   [1] expanded (default — paid WoS API Expanded, /api/wos)")
        print("   [2] starter  (WoS Starter API v1, supports 50 req/day Free Trial)")
        pick = _read_input("   Choice [1-2] (Enter=keep): ")
        if pick == "1":
            lines = set_env_var(lines, "WOS_API_MODE", "expanded")
        elif pick == "2":
            lines = set_env_var(lines, "WOS_API_MODE", "starter")

    if is_valid_env_value(get_line_env_value(lines, "SCOPUS_API_KEY")):
        scopus_spec = PROVIDER_SPECS_BY_ID["scopus"]
        lines = _prompt_single_credential(
            lines=lines,
            var="SCOPUS_INSTTOKEN",
            title="Scopus Institutional Token (Optional COMPLETE View)",
            tier=scopus_spec.tier,
            default_signup_url=scopus_spec.signup_url,
            reconfigure=reconfigure,
        )
        save_env_lines(env_path, lines)

    lines = _prompt_openaire_mode(lines, env_path, reconfigure=reconfigure)

    print("\nOptional upgrade keys (press Enter to skip quickly):")
    for var, pid in OPTIONAL_UPGRADE_VARS:
        spec = PROVIDER_SPECS_BY_ID[pid]
        prompt_title = (
            "DOAJ (Optional — Publisher Upload Only)"
            if var == "DOAJ_API_KEY"
            else f"{spec.name} (Optional Upgrade)"
        )
        lines = _prompt_single_credential(
            lines=lines,
            var=var,
            title=prompt_title,
            tier=spec.tier,
            default_signup_url=spec.signup_url,
            reconfigure=reconfigure,
        )
        save_env_lines(env_path, lines)

    save_env_lines(env_path, lines)
    return lines


def _print_mcp_prereq_status() -> tuple[bool, bool]:
    has_uv = shutil.which("uv") is not None and shutil.which("uvx") is not None
    has_git = shutil.which("git") is not None
    has_npx = shutil.which("npx") is not None
    print(
        f"   MCP Prerequisites: uv/uvx={'OK' if has_uv else 'MISSING'} | "
        f"git={'OK' if has_git else 'MISSING'} | "
        f"npx={'OK' if has_npx else 'MISSING (scix-mcp only)'}"
    )
    if not has_uv:
        print("   Install uv:")
        if os.name == "nt":
            print("     Windows   : winget install --id=astral-sh.uv -e")
        elif sys.platform == "darwin":
            print("     macOS     : brew install uv")
        else:
            print("     Linux     : brew install uv  (or: pipx install uv)")
        print("     Guide     : https://docs.astral.sh/uv/getting-started/installation/")
    if not has_git:
        print("   Install git:")
        if os.name == "nt":
            print("     Windows   : winget install Git.Git")
        elif sys.platform == "darwin":
            print("     macOS     : xcode-select --install")
        else:
            print("     Linux     : sudo apt install git")
    return has_uv, has_git


def _hermes_saved_server_names(hermes_cli: str) -> set[str]:
    """Query 'hermes mcp list --json' to verify which servers were actually persisted."""
    try:
        res = subprocess.run(
            [hermes_cli, "mcp", "list", "--json"],
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode != 0 or not res.stdout.strip():
            return set()
        items = json.loads(res.stdout)
        if isinstance(items, list):
            return {str(item.get("name", "")) for item in items if isinstance(item, dict) and item.get("name")}
    except (OSError, json.JSONDecodeError):
        pass
    return set()


def _is_live_secret_env(key: str, val: object) -> bool:
    if key.endswith("_EMAIL"):
        return False
    text = str(val or "").strip()
    if not text or (text.startswith("${") and text.endswith("}")):
        return False
    return is_valid_env_value(text)


def _server_has_inline_secrets(
    name: str,
    cfg: dict,
    serpapi_key: str,
    *,
    cli_passes_serpapi_header: bool = False,
) -> bool:
    """Return True if configuring this server via CLI would place a live secret on process argv."""
    if name == "serpapi-mcp":
        return bool(cli_passes_serpapi_header and is_valid_env_value(serpapi_key))
    env_items = cfg.get("env") or {}
    return any(_is_live_secret_env(ek, ev) for ek, ev in env_items.items())


def _configure_hermes_mcp(servers: dict[str, dict], serpapi_key: str) -> None:
    hermes_cli = shutil.which("hermes")
    cli_eligible = {
        n: c
        for n, c in servers.items()
        if not _server_has_inline_secrets(n, c, serpapi_key, cli_passes_serpapi_header=False)
    }
    cli_skipped = {n: c for n, c in servers.items() if n not in cli_eligible}
    missing_or_failed = dict(servers)
    if hermes_cli and cli_eligible:
        cli_ok = True
        for name, cfg in cli_eligible.items():
            if name == "serpapi-mcp":
                if serpapi_key:
                    print(f"   [INFO] Hermes will prompt for auth confirmation & pasting Bearer token SERPAPI_API_KEY ({mask_secret(serpapi_key)}).")
                cmd = [
                    hermes_cli, "mcp", "add", name,
                    "--url", "https://mcp.serpapi.com/mcp",
                    "--auth", "header",
                ]
            elif "serverUrl" in cfg:
                cmd = [hermes_cli, "mcp", "add", name, "--url", cfg["serverUrl"]]
            else:
                cmd = [hermes_cli, "mcp", "add", name, "--command", cfg["command"]]
                env_items = cfg.get("env") or {}
                if env_items:
                    cmd.append("--env")
                    cmd.extend(f"{ek}={ev}" for ek, ev in env_items.items())
                cmd_args = cfg.get("args") or []
                if cmd_args:
                    cmd.append("--args")
                    cmd.extend(cmd_args)
            try:
                res = subprocess.run(cmd, check=False)
            except OSError:
                cli_ok = False
                break
            if res.returncode != 0:
                cli_ok = False
                break

        if cli_ok:
            saved_names = _hermes_saved_server_names(hermes_cli)
            missing_or_failed = {n: c for n, c in cli_eligible.items() if n not in saved_names}
            missing_or_failed.update(cli_skipped)
            if not missing_or_failed:
                print("   [OK] Hermes MCP added via 'hermes mcp add'.")
                return
            added = [n for n in cli_eligible if n not in missing_or_failed]
            if added:
                print(f"   [OK] Hermes MCP added via 'hermes mcp add': {', '.join(added)}")
        else:
            saved_names = _hermes_saved_server_names(hermes_cli)
            missing_or_failed = {n: c for n, c in cli_eligible.items() if n not in saved_names} or dict(cli_eligible)
            missing_or_failed.update(cli_skipped)

    if cli_skipped:
        print(
            f"   [INFO] Omitted secret-bearing server(s) ({', '.join(cli_skipped)}) from CLI argv to prevent process-list exposure."
        )
    print("\n   [Hermes Fallback] Add the following snippet to ~/.hermes/config.yaml (ensure 'pip install mcp'):")
    print("   # Hermes natively expands ${VAR} from ~/.hermes/.env or OS env (or replace with literal values)")
    print("   mcp_servers:")
    for name, cfg in missing_or_failed.items():
        if name == "serpapi-mcp":
            print("     serpapi-mcp:")
            print("       url: \"https://mcp.serpapi.com/mcp\"")
            print("       headers:")
            print("         Authorization: \"Bearer ${SERPAPI_API_KEY}\"")
        elif "serverUrl" in cfg:
            print(f"     {name}:")
            print(f"       url: \"{cfg['serverUrl']}\"")
        else:
            print(f"     {name}:")
            print(f"       command: \"{cfg['command']}\"")
            print(f"       args: {json.dumps(cfg.get('args', []))}")
            if cfg.get("env"):
                print("       env:")
                for ek in cfg["env"]:
                    print(f"         {ek}: \"${{{ek}}}\"")


def _merge_json_host_mcp(host: str, label: str, servers: dict[str, dict], serpapi_key: str) -> None:
    cfg_path = setup_core._json_host_path(host)
    if cfg_path is None:
        raise ValueError(f"Unsupported JSON MCP host: {host}")
    host_servers, root_key = setup_core._host_specific_servers(host, servers, serpapi_key)
    if root_key == "mcpServers":
        path, bak = safe_merge_mcp_config(cfg_path, host_servers)
    else:
        path, bak = safe_merge_mcp_config(cfg_path, host_servers, root_key=root_key)
    print(f"   [OK] {label} MCP merged into {path}" + (f" (backup: {bak})" if bak else ""))


def _configure_claude_mcp(servers: dict[str, dict], serpapi_key: str) -> None:
    claude_cli = shutil.which("claude")
    has_secrets = any(
        _server_has_inline_secrets(n, c, serpapi_key, cli_passes_serpapi_header=True)
        for n, c in servers.items()
    )
    if claude_cli and not has_secrets:
        all_ok = True
        for name, cfg in servers.items():
            if name == "serpapi-mcp":
                cmd = [
                    claude_cli, "mcp", "add", "-s", "user", "--transport", "http",
                    name, "https://mcp.serpapi.com/mcp",
                    "--header", "Authorization: Bearer ${SERPAPI_API_KEY}",
                ]
            elif "serverUrl" in cfg:
                cmd = [
                    claude_cli, "mcp", "add", "-s", "user", "--transport", "http",
                    name, cfg["serverUrl"],
                ]
            else:
                cmd = [claude_cli, "mcp", "add", "-s", "user", name]
                for ek, ev in (cfg.get("env") or {}).items():
                    cmd.extend(["-e", f"{ek}={ev}"])
                cmd.append("--")
                cmd.append(cfg["command"])
                cmd.extend(cfg.get("args", []))
            try:
                res = subprocess.run(cmd, check=False)
            except OSError:
                all_ok = False
                break
            if res.returncode != 0:
                all_ok = False
                break
        if all_ok:
            print("   [OK] Claude Code MCP added via 'claude mcp add -s user'.")
            return

    _merge_json_host_mcp("claude", "Claude Code", servers, serpapi_key)


def _configure_codex_mcp(servers: dict[str, dict], serpapi_key: str) -> None:
    codex_cli = shutil.which("codex")
    cli_eligible = {
        n: c
        for n, c in servers.items()
        if not _server_has_inline_secrets(n, c, serpapi_key, cli_passes_serpapi_header=False)
    }
    snippet_servers = {n: c for n, c in servers.items() if n not in cli_eligible}
    if codex_cli and cli_eligible:
        all_ok = True
        for name, cfg in cli_eligible.items():
            if name == "serpapi-mcp":
                cmd = [codex_cli, "mcp", "add", name, "--url", "https://mcp.serpapi.com/mcp"]
            elif "serverUrl" in cfg:
                cmd = [codex_cli, "mcp", "add", name, "--url", cfg["serverUrl"]]
            else:
                cmd = [codex_cli, "mcp", "add", name]
                for ek, ev in (cfg.get("env") or {}).items():
                    cmd.extend(["--env", f"{ek}={ev}"])
                cmd.append("--")
                cmd.append(cfg["command"])
                cmd.extend(cfg.get("args", []))
            try:
                res = subprocess.run(cmd, check=False)
            except OSError:
                all_ok = False
                break
            if res.returncode != 0:
                all_ok = False
                break
        if all_ok:
            print(f"   [OK] Codex MCP added via 'codex mcp add': {', '.join(cli_eligible)}.")
            if "serpapi-mcp" in cli_eligible:
                print("   [Codex Note] Codex does NOT interpolate ${VAR} in ~/.codex/config.toml.")
                print("   Recommended (no plaintext secret): set SERPAPI_API_KEY in your OS env (export / setx) and add:")
                print("   [mcp_servers.serpapi-mcp]")
                print('   bearer_token_env_var = "SERPAPI_API_KEY"')
                print("   Or replace ${SERPAPI_API_KEY} with your literal key from .env under:")
                print("   [mcp_servers.serpapi-mcp.http_headers]")
                print('   Authorization = "Bearer ${SERPAPI_API_KEY}"')
            if not snippet_servers:
                return
        else:
            snippet_servers = dict(servers)

    if not codex_cli or not cli_eligible:
        snippet_servers = dict(servers)
    if codex_cli and cli_eligible and snippet_servers != servers:
        print(
            f"   [INFO] Omitted secret-bearing server(s) ({', '.join(snippet_servers)}) from CLI argv to prevent process-list exposure."
        )
    print("\n   [Codex Fallback] Add the following snippet to ~/.codex/config.toml:")
    print("   # Note: Codex does NOT interpolate ${VAR} in config.toml. Either replace ${VAR} with literal values")
    print("   # from .env, OR export/setx the env vars in your OS shell and use bearer_token_env_var / env_vars.")
    for name, cfg in snippet_servers.items():
        print(f"   [mcp_servers.{name}]")
        if name == "serpapi-mcp":
            print('   url = "https://mcp.serpapi.com/mcp"')
            print('   [mcp_servers.serpapi-mcp.http_headers]')
            print('   Authorization = "Bearer ${SERPAPI_API_KEY}"')
        elif "serverUrl" in cfg:
            print(f'   url = "{cfg["serverUrl"]}"')
        else:
            print(f'   command = {json.dumps(cfg["command"])}')
            print(f'   args = {json.dumps(cfg.get("args", []))}')
            if cfg.get("env"):
                print(f"   [mcp_servers.{name}.env]")
                for ek in cfg["env"]:
                    print(f'   {ek} = "${{{ek}}}"')


def _configure_cursor_mcp(servers: dict[str, dict], serpapi_key: str) -> None:
    _merge_json_host_mcp("cursor", "Cursor", servers, serpapi_key)


def _configure_windsurf_mcp(servers: dict[str, dict], serpapi_key: str) -> None:
    _merge_json_host_mcp("windsurf", "Windsurf", servers, serpapi_key)


def _configure_gemini_cli_mcp(servers: dict[str, dict], serpapi_key: str) -> None:
    _merge_json_host_mcp("gemini", "Gemini CLI", servers, serpapi_key)


def _configure_opencode_mcp(servers: dict[str, dict], serpapi_key: str) -> None:
    _merge_json_host_mcp("opencode", "OpenCode", servers, serpapi_key)


def _configure_copilot_mcp(servers: dict[str, dict], serpapi_key: str) -> None:
    _merge_json_host_mcp("copilot", "GitHub Copilot", servers, serpapi_key)


def _parse_mcp_selection(raw_tokens: list[str]) -> list[str]:
    """Resolve MCP server names, numbers (1-11), or 'all' into canonical MCP IDs."""
    return setup_core._parse_mcp_selection(
        raw_tokens,
        on_unknown=lambda tok: print(f"   [WARNING] Unknown MCP server '{tok}' (ignored)."),
    )


def _offer_mendeley_login(auth_bin: Path) -> None:
    """Optionally run the browser OAuth login; credentials go through the child env, never argv or .env."""
    saved = setup_core.check_mendeley_auth_status()
    if _read_input(f"   {'Mendeley login already saved. Log in again' if saved else 'Authenticate Mendeley now'}? (y/N): ").lower() not in ("y", "yes"):
        if not saved:
            print(f"   Run this later: {setup_core.mendeley_login_command(auth_bin)}")
        return
    print("   1. Register an app at https://dev.mendeley.com/myapps.html (flow: Authorization code).")
    print("   2. Redirect URL: http://localhost:8585/callback")
    print("   3. Client ID is the numeric app ID, not your email. Client Secret is not your password.")
    print("   Use a trusted network: the upstream login helper listens on all interfaces until the browser returns.")
    client_id = _read_input("   Client ID: ")
    client_secret = getpass.getpass("   Client Secret (hidden): ").strip()
    if not client_id or not client_secret:
        print("   Mendeley login skipped (empty Client ID or Client Secret).")
        return
    env = {**os.environ, "MENDELEY_CLIENT_ID": client_id, "MENDELEY_CLIENT_SECRET": client_secret}
    try:
        code = subprocess.run([str(auth_bin), "login"], check=False, env=env).returncode
    except OSError as exc:
        print(f"   [WARNING] Could not start mendeley-auth: {redact_secrets(str(exc))}")
        return
    print("   [OK] Mendeley login saved." if code == 0 else f"   [WARNING] mendeley-auth login failed (exit {code}).")


def run_stage_4_mcp(
    lines: list[str],
    default_platforms: list[str],
    selected_mcp_ids: Optional[list[str]] = None,
    dry_run: bool = False,
) -> None:
    print("\n=== STAGE 4/4: MCP AUTO-SETUP & SAFE MERGE" + (" (DRY-RUN)" if dry_run else "") + " ===")
    has_uv, has_git = _print_mcp_prereq_status()

    if selected_mcp_ids is not None:
        selected_mcps = _parse_mcp_selection(selected_mcp_ids)
        if selected_mcps:
            print(f"   Selected MCP server(s) (--mcp): {', '.join(selected_mcps)}")
    else:
        print("\nSelect MCP Server(s) to install:")
        print("  [1] pubmed-mcp        (auto-clone aeghnnsw/pubmed-mcp + isolated venv)")
        print("  [2] arxiv-mcp-server  (uvx, absolute storage path, requires Python 3.11+)")
        print("  [3] paper-search-mcp  (uvx, multi-database)")
        print("  [4] serpapi-mcp       (Remote Streamable HTTP for Google Scholar)")
        print("  [5] openalex-mcp      (Official OpenAlex Remote Streamable HTTP + OAuth 2.1)")
        print("  [6] hal-mcp           (Official CCSD HAL Remote Streamable HTTP, free without auth)")
        print("  [7] scix-mcp          (Official adsabs/scix-mcp via npx, requires Node.js & NASA_ADS_API_KEY)")
        print("  [8] sitaka-mcp        (Built-in zero-dependency stdio server for all 25 providers + SUPP.AI + Shamela)")
        print("  [9] shamela-mcp       (Official Maktabah Shamela Remote Streamable HTTP, 8,000+ books, free without auth)")
        print(" [10] mendeley-mcp      (Isolated venv, your Mendeley library, requires OAuth login)")
        print(" [11] All")
        print("  [0] Skip (default)")
        mcp_pick = _read_input("MCP choices [0-11, comma-separated] (default: 0): ") or "0"
        selected_mcps = _parse_mcp_selection([mcp_pick])

    if not selected_mcps:
        print("   Stage 4 MCP skipped.")
        return

    # Host selection
    valid_hosts = (
        "antigravity",
        "hermes",
        "claude",
        "codex",
        "cursor",
        "windsurf",
        "gemini",
        "opencode",
        "copilot",
    )
    normalized_defaults = [p.lower() for p in default_platforms if p.lower() in valid_hosts]
    if normalized_defaults:
        hosts = normalized_defaults
        print(f"   Target MCP host(s) (from installer): {', '.join(hosts)}")
    else:
        print("\nSelect target AI Agent host(s) for MCP:")
        print("  1. Antigravity     (~/.gemini/config/mcp_config.json)")
        print("  2. Hermes          (~/.hermes/config.yaml)")
        print("  3. Claude Code     (~/.claude.json)")
        print("  4. Codex           (~/.codex/config.toml)")
        print("  5. Cursor          (~/.cursor/mcp.json)")
        print("  6. Windsurf        (~/.codeium/windsurf/mcp_config.json)")
        print("  7. Gemini CLI      (~/.gemini/settings.json)")
        print("  8. OpenCode        (~/.config/opencode/opencode.json)")
        print("  9. GitHub Copilot  (~/.copilot/mcp-config.json)")
        print(" 10. All")
        host_pick = _read_input("Host choices [1-10, comma-separated] (default: 1): ") or "1"
        host_map = {
            "1": "antigravity",
            "2": "hermes",
            "3": "claude",
            "4": "codex",
            "5": "cursor",
            "6": "windsurf",
            "7": "gemini",
            "8": "opencode",
            "9": "copilot",
        }
        host_aliases = {
            "claude-code": "claude",
            "gemini-cli": "gemini",
            "github-copilot": "copilot",
        }
        hosts = []
        for tok in host_pick.replace(" ", ",").split(","):
            tok = tok.strip().lower()
            if tok in ("10", "all"):
                hosts = list(valid_hosts)
                break
            resolved = host_map.get(tok) or host_aliases.get(tok) or (tok if tok in valid_hosts else None)
            if resolved and resolved not in hosts:
                hosts.append(resolved)

    if not hosts:
        print("   No host selected; MCP setup cancelled.")
        return

    env_map = setup_core._extract_mcp_env_map(lines)

    pubmed_paths: Optional[tuple[Path, Path]] = None
    if "pubmed-mcp" in selected_mcps:
        if dry_run:
            install_dir = Path.home() / ".sitaka" / "mcp-servers" / "pubmed-mcp"
            venv_py = (
                install_dir / ".venv" / "Scripts" / "python.exe"
                if os.name == "nt"
                else install_dir / ".venv" / "bin" / "python"
            )
            pubmed_paths = (venv_py, install_dir / "server.py")
            print(f"   [DRY-RUN] Would clone/update pubmed-mcp at {install_dir}")
        elif not has_git:
            print("   [SKIP] pubmed-mcp skipped because 'git' was not found.")
            selected_mcps = [m for m in selected_mcps if m != "pubmed-mcp"]
        else:
            try:
                pubmed_paths = install_pubmed_mcp()
                print(f"   [OK] pubmed-mcp ready at {pubmed_paths[1]}")
            except Exception as exc:  # noqa: BLE001
                print(f"   [WARNING] Failed to install pubmed-mcp: {redact_secrets(str(exc))}")
                selected_mcps = [m for m in selected_mcps if m != "pubmed-mcp"]

    mendeley_paths: Optional[tuple[Path, Path]] = None
    mendeley_dups = setup_core.find_mendeley_duplicates(hosts) if "mendeley-mcp" in selected_mcps else {}
    for host, dup in mendeley_dups.items():
        print(f"   [SKIP] {setup_core.mendeley_skip_message(host, dup['name'])}")
    if mendeley_dups and len(mendeley_dups) == len(hosts):
        selected_mcps = [m for m in selected_mcps if m != "mendeley-mcp"]
    if "mendeley-mcp" in selected_mcps:
        if dry_run:
            mendeley_paths = setup_core.mendeley_mcp_paths()
            print(f"   [DRY-RUN] Would install {setup_core.MENDELEY_MCP_SPEC} at {mendeley_paths[0].parent.parent}")
        else:
            try:
                mendeley_paths = install_mendeley_mcp()
                print(f"   [OK] mendeley-mcp ready at {mendeley_paths[0]}")
            except Exception as exc:  # noqa: BLE001
                print(f"   [WARNING] Failed to install mendeley-mcp: {redact_secrets(str(exc))}")
                selected_mcps = [m for m in selected_mcps if m != "mendeley-mcp"]

    if any(m in selected_mcps for m in ("arxiv-mcp-server", "paper-search-mcp")) and not has_uv:
        print("   [WARNING] 'uv/uvx' is not installed — arxiv-mcp-server & paper-search-mcp require uvx at runtime.")
    if "scix-mcp" in selected_mcps and shutil.which("npx") is None:
        print("   [WARNING] 'npx' is not installed — scix-mcp requires Node.js (npx) at runtime.")

    arxiv_storage = (Path.home() / ".sitaka" / "arxiv_papers").resolve()
    if "arxiv-mcp-server" in selected_mcps:
        if dry_run:
            print(f"   [DRY-RUN] Would ensure arXiv storage directory: {arxiv_storage}")
        else:
            arxiv_storage.mkdir(parents=True, exist_ok=True)
            print(f"   [OK] Created arXiv storage directory: {arxiv_storage}")

    if "serpapi-mcp" in selected_mcps and not is_valid_env_value(env_map.get("SERPAPI_API_KEY")):
        print("   [INFO] SERPAPI_API_KEY is not set; serpapi-mcp will use placeholder ${SERPAPI_API_KEY}.")

    servers = _build_mcp_payloads(
        selected_mcps,
        env_map,
        pubmed_paths,
        arxiv_storage,
        mendeley_command=mendeley_paths[0] if mendeley_paths else None,
    )
    if not servers:
        print("   No MCP servers ready to configure.")
        return

    if dry_run:
        secret_values = [
            v
            for k, v in env_map.items()
            if not k.endswith("_EMAIL") and is_valid_env_value(v)
        ]
        serpapi_key = env_map.get("SERPAPI_API_KEY", "") if is_valid_env_value(env_map.get("SERPAPI_API_KEY")) else ""
        print("\n   [DRY-RUN] No files were modified and no external CLIs were executed.")
        for host in hosts:
            target = HOST_CONFIG_TARGETS.get(host, host)
            print(f"   [DRY-RUN] Host '{host}' -> {target}")
            if setup_core._json_host_path(host) is not None:
                host_servers, root_key = setup_core._host_specific_servers(host, servers, serpapi_key)
                print(json.dumps({root_key: _redact_preview_value(host_servers, secret_values)}, indent=2, ensure_ascii=False))
            else:
                print(json.dumps({"mcpServers": _redact_preview_value(servers, secret_values)}, indent=2, ensure_ascii=False))
        return

    serpapi_key = env_map.get("SERPAPI_API_KEY", "") if is_valid_env_value(env_map.get("SERPAPI_API_KEY")) else ""

    all_servers = servers
    for host in hosts:
        servers = {k: v for k, v in all_servers.items() if k != "mendeley-mcp" or host not in mendeley_dups}
        if not servers:
            continue
        try:
            if host == "antigravity":
                _merge_json_host_mcp("antigravity", "Antigravity", servers, serpapi_key)
            elif host == "hermes":
                _configure_hermes_mcp(servers, serpapi_key)
            elif host == "claude":
                _configure_claude_mcp(servers, serpapi_key)
            elif host == "codex":
                _configure_codex_mcp(servers, serpapi_key)
            elif host == "cursor":
                _configure_cursor_mcp(servers, serpapi_key)
            elif host == "windsurf":
                _configure_windsurf_mcp(servers, serpapi_key)
            elif host == "gemini":
                _configure_gemini_cli_mcp(servers, serpapi_key)
            elif host == "opencode":
                _configure_opencode_mcp(servers, serpapi_key)
            elif host == "copilot":
                _configure_copilot_mcp(servers, serpapi_key)
        except (json.JSONDecodeError, ValueError, OSError) as exc:
            print(f"   [ERROR] Failed to configure MCP for '{host}': {redact_secrets(str(exc))}")

    if mendeley_paths is not None:
        if sys.stdin.isatty():
            _offer_mendeley_login(mendeley_paths[1])
        elif not setup_core.check_mendeley_auth_status():
            print(f"   [INFO] Mendeley login still needed. Run: {setup_core.mendeley_login_command(mendeley_paths[1])}")

    if "openalex-mcp" in all_servers and "antigravity" in hosts and not setup_core.check_openalex_bridge_auth_status():
        print(
            "   [INFO] OpenAlex bridge sign-in needed for Antigravity. "
            "Run: sitaka-research openalex-bridge login"
        )


def run_uninstall_mcp(
    mcps: list[str],
    hosts: list[str],
    *,
    dry_run: bool = False,
    remove_venv: bool = False,
) -> int:
    """Preview, confirm (on a terminal), then remove MCP entries. Leaves .env and saved credentials alone."""

    def report(dry: bool) -> dict:
        res = setup_core.preview_or_apply_uninstall_mcp(mcps, hosts, dry_run=dry, remove_venv=remove_venv)
        tag = "[DRY-RUN] " if dry else ""
        for row in res.get("results", []):
            print(f"   {tag}{row['host']} ({row['path']}): {row['message']}")
            for cmd in row["commands"]:
                print(f"      {cmd}")
            if row.get("backup_path"):
                print(f"      Backup: {row['backup_path']}")
        for venv in res.get("venvs", []):
            print(f"   {tag}{venv['mcp']} environment ({venv['path']}): {venv['message'] or venv['status']}")
        for warning in res.get("warnings", []):
            print(f"   [WARNING] {warning}")
        if res.get("mendeley_logout_command"):
            print(f"      {res['mendeley_logout_command']}")
        if not res["ok"]:
            print(f"   [ERROR] {res['error']}", file=sys.stderr)
        return res

    print("\n=== UNINSTALL MCP SERVERS" + (" (DRY-RUN)" if dry_run else "") + " ===")
    if dry_run or sys.stdin.isatty():
        preview = report(True)
        if dry_run or not preview["ok"]:
            return 0 if preview["ok"] else 1
        try:
            answer = _read_input("   Remove now? (y/N): ").lower()
        except EOFError:  # Windows reports NUL as a terminal
            print("\n   [EOF] No answer given. Nothing changed.")
            return 1
        if answer not in ("y", "yes"):
            print("   Cancelled. Nothing changed.")
            return 0
    return 0 if report(False)["ok"] else 1


def run_interactive(
    env_path: Path,
    reconfigure: bool = False,
    platforms: Optional[list[str]] = None,
    stage: Optional[int] = None,
    mcps: Optional[list[str]] = None,
    dry_run: bool = False,
) -> None:
    if dry_run and stage == 4:
        lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.is_file() else []
    else:
        lines = sync_env_template(env_path, example_path=_resolve_example_env())
    load_env(env_path, override=True)
    print_status_table()

    if stage in (None, 1):
        lines = run_stage_1_email(lines, env_path, reconfigure=reconfigure)
    if stage in (None, 2):
        lines = run_stage_2_packages(lines, env_path, reconfigure=reconfigure)
    if stage in (None, 3):
        lines = run_stage_3_branches_and_upgrades(lines, env_path, reconfigure=reconfigure)
    if stage in (None, 4):
        run_stage_4_mcp(lines, default_platforms=platforms or [], selected_mcp_ids=mcps, dry_run=dry_run)

    if dry_run and stage == 4:
        return

    save_env_lines(env_path, lines)
    load_env(env_path, override=True)
    print_status_table()
    print(f"Configuration saved to: {env_path}")
    if shutil.which("sitaka-research"):
        doctor_cmd = "sitaka-research doctor"
    elif os.name == "nt":
        doctor_cmd = r".\.venv\Scripts\sitaka-research.exe doctor"
    else:
        doctor_cmd = "./.venv/bin/sitaka-research doctor"
    print(f"Run '{doctor_cmd}' anytime to check API Key status.")


def _parse_platforms(raw_platforms: Optional[list[str]]) -> list[str]:
    return setup_core._parse_platforms(raw_platforms)


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Sitaka Academic Research Suite 4-Stage Setup Wizard")
    parser.add_argument("--check", action="store_true", help="Show provider status without prompting")
    parser.add_argument("--reconfigure", action="store_true", help="Allow updating existing API keys/emails")
    parser.add_argument(
        "--sync-env",
        action="store_true",
        help="Create or sync .env from .env.example without prompting",
    )
    parser.add_argument(
        "--platforms",
        nargs="*",
        default=[],
        help="Default MCP hosts (antigravity, hermes, claude, codex, cursor, windsurf, gemini, opencode, copilot)",
    )
    parser.add_argument(
        "--stage",
        type=int,
        choices=[1, 2, 3, 4, 5],
        default=None,
        help="Run or open a specific setup stage (1=Email, 2=Packages, 3=Branches, 4=Connect AI, 5=Finish [GUI])",
    )
    parser.add_argument(
        "--mcp",
        nargs="*",
        default=None,
        help="Pre-select MCP servers for Stage 4 (e.g., sitaka-mcp hal-mcp or 'all')",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview Stage 4 MCP host changes without cloning, invoking CLIs, or writing config files",
    )
    parser.add_argument(
        "--gui",
        "--window",
        dest="gui",
        action="store_true",
        help="Open the standalone desktop Setup Wizard window (local HTTP server + Chromium/Edge App Mode)",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="With --gui, print the local wizard URL without auto-opening a browser window",
    )
    parser.add_argument(
        "--uninstall",
        action="store_true",
        help="Remove the --mcp servers from the --platforms hosts (backs up each config; keeps venvs and logins)",
    )
    parser.add_argument(
        "--remove-venv",
        action="store_true",
        help="With --uninstall, also delete the isolated pubmed-mcp / mendeley-mcp environment",
    )
    parser.add_argument("--env", type=Path, default=None, help="Target .env file path")
    args = parser.parse_args(argv)
    target_env = args.env if args.env is not None else default_env_path()

    if args.remove_venv and not args.uninstall:
        print("Error: --remove-venv can only be used together with --uninstall.", file=sys.stderr)
        return 1
    if args.uninstall:
        if args.gui or args.check or args.sync_env or args.reconfigure or args.stage not in (None, 4):
            print("Error: --uninstall works only with --stage 4, --mcp, --platforms, --remove-venv, and --dry-run.", file=sys.stderr)
            return 1
        if not args.mcp or not args.platforms:
            print("Error: --uninstall needs --mcp and --platforms.", file=sys.stderr)
            return 1
        return run_uninstall_mcp(args.mcp, args.platforms, dry_run=args.dry_run, remove_venv=args.remove_venv)

    if args.no_browser and not args.gui:
        print("Error: --no-browser can only be used together with --gui / --window.", file=sys.stderr)
        return 1

    if not args.gui and args.stage == 5:
        print("Error: --stage 5 (Finish & Verify) is only available with --gui / --window.", file=sys.stderr)
        return 1

    if args.gui:
        if args.check or args.sync_env or args.dry_run:
            print("Error: --gui / --window cannot be combined with --check, --sync-env, or --dry-run.", file=sys.stderr)
            return 1
        from .setup_gui import run_standalone_wizard

        return run_standalone_wizard(
            env_path=target_env,
            stage=args.stage,
            platforms=_parse_platforms(args.platforms),
            mcps=_parse_mcp_selection(args.mcp) if args.mcp is not None else None,
            open_browser=not args.no_browser,
        )

    if args.sync_env:
        existed = target_env.exists()
        before = target_env.read_text(encoding="utf-8") if existed else ""
        sync_env_template(target_env, example_path=_resolve_example_env())
        after = target_env.read_text(encoding="utf-8")
        if not existed:
            print(f"  Created {target_env.name} from .env.example.")
        elif after != before:
            print(f"  Synced new variables from .env.example into {target_env.name}.")
        else:
            print(f"  {target_env.name} is already up to date with .env.example.")
        return 0

    load_env(target_env)
    if args.check:
        print_status_table()
        return 0

    try:
        run_interactive(
            env_path=target_env,
            reconfigure=args.reconfigure,
            platforms=_parse_platforms(args.platforms),
            stage=args.stage,
            mcps=args.mcp,
            dry_run=args.dry_run,
        )
    except KeyboardInterrupt:
        print("\n[INTERRUPTED] Setup stopped by user. Any completed stages were already saved to .env.")
        return 130
    except EOFError:
        print("\n[EOF] Input stream ended. Any completed stages were already saved to .env.")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
