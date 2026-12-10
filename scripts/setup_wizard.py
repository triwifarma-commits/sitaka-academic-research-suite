#!/usr/bin/env python3
"""Interactive 4-Stage Setup Wizard & MCP Auto-Setup for Sitaka Academic Research Suite.

Features:
- Zero external dependencies (works on any Python 3.10+)
- Progressive .env sync & save after every stage (Ctrl+C safe)
- 3-state live API key validation ('valid' / 'invalid' / 'unverified')
- Reconfigure mode (--reconfigure) with secret masking
- Automated MCP server installation & safe atomic merge (Antigravity, Hermes, Claude Code, Codex)
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path
from typing import Literal, Optional

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from sitaka_research.config import (  # noqa: E402
    PROVIDER_SPECS,
    PROVIDER_SPECS_BY_ID,
    get_env,
    is_valid_env_value,
    load_env,
    parse_dotenv_line,
)

PingStatus = Literal["valid", "invalid", "unverified"]

SHARED_EMAIL_VARS: tuple[str, ...] = (
    "OPENALEX_EMAIL",
    "CROSSREF_EMAIL",
    "UNPAYWALL_EMAIL",
    "NCBI_EMAIL",
)

PACKAGE_FREE_KEY_PROVIDERS: tuple[str, ...] = ("core", "nasa_ads", "scopus")
PACKAGE_FREEMIUM_PROVIDERS: tuple[str, ...] = (
    "springer_nature",
    "google_scholar",
)
PACKAGE_INSTITUTIONAL_PROVIDERS: tuple[str, ...] = (
    "ieee_xplore",
    "semantic_scholar",
)
PACKAGE_PAID_PROVIDERS: tuple[str, ...] = ("web_of_science",)
PACKAGE_COMMERCIAL_PROVIDERS: tuple[str, ...] = (
    PACKAGE_FREEMIUM_PROVIDERS + ("ieee_xplore",) + PACKAGE_PAID_PROVIDERS
)
OPTIONAL_UPGRADE_VARS: tuple[tuple[str, str], ...] = (
    ("OPENALEX_API_KEY", "openalex"),
    ("NCBI_API_KEY", "pubmed"),
    ("ZENODO_ACCESS_TOKEN", "zenodo"),
    ("CROSSREF_PLUS_API_KEY", "crossref"),
)

KEY_SIGNUP_URLS: dict[str, str] = {
    "OPENALEX_API_KEY": "https://openalex.org/settings/api-key",
    "CROSSREF_PLUS_API_KEY": "https://manage.crossref.org/keys",
    "NCBI_API_KEY": "https://account.ncbi.nlm.nih.gov/settings/",
}

LOGIN_HINTS: dict[str, str] = {
    "OPENALEX_API_KEY": "Login di openalex.org -> Settings -> API Key (opsional, naikkan budget 10x).",
    "OPENALEX_EMAIL": "Cukup ketik email aktif Anda (tidak perlu daftar akun).",
    "CROSSREF_EMAIL": "Cukup ketik email aktif Anda untuk Polite Pool gratis.",
    "CROSSREF_PLUS_API_KEY": "Khusus pelanggan berbayar Metadata Plus (manage.crossref.org/keys). Tekan Enter jika gratis.",
    "UNPAYWALL_EMAIL": "Wajib ketik email aktif Anda (gratis, tanpa daftar akun).",
    "NCBI_EMAIL": "Email untuk kepatuhan NCBI E-utilities & pubmed-mcp.",
    "ZENODO_ACCESS_TOKEN": "Login Zenodo -> New Token (opsional, naikkan limit 25 -> 100/page).",
    "SEMANTIC_SCHOLAR_API_KEY": "Public pool gratis tanpa key; daftar API key dedicated BUTUH EMAIL INSTITUSI (email pribadi ditolak).",
    "NCBI_API_KEY": "Login ncbi.nlm.nih.gov/account -> klik email/username di kanan atas -> Account Settings (atau langsung account.ncbi.nlm.nih.gov/settings/) -> API Key Management (1 key aktif per akun; opsional, 3 -> 10 req/s).",
    "CORE_API_KEY": "Freemium (ada tier gratis & berbayar): daftar gratis di core.ac.uk/services/api (1.000 token/hari + full-text).",
    "NASA_ADS_API_KEY": "Login SciX / NASA ADS (scixplorer.org / ui.adsabs.harvard.edu, BUKAN api.nasa.gov) -> Settings -> API Token (5.000/hari gratis).",
    "SCOPUS_API_KEY": "Free Dev Key: login dev.elsevier.com -> My API Key -> Create (view STANDARD gratis; full-text butuh institusi).",
    "SPRINGER_API_KEY": "Freemium: daftar Free Tier di dev.springernature.com (hanya Metadata API v2; mode openaccess/TDM butuh lisensi khusus).",
    "IEEE_API_KEY": "BUTUH EMAIL INSTITUSI/PERUSAHAAN: register di developer.ieee.org -> My Apps -> API Key (full-text berbayar).",
    "SERPAPI_API_KEY": "Freemium: daftar di serpapi.com (100 pencarian gratis/bulan; berbayar di atas kuota) -> Dashboard -> API Key.",
    "WOS_API_KEY": "BERBAYAR / LISENSI INSTITUSI CLARIVATE: daftar aplikasi di developer.clarivate.com/apis/wos -> tunggu approval kontrak.",
}

PUBMED_MCP_REPO = "https://github.com/aeghnnsw/pubmed-mcp.git"


def mask_secret(value: str) -> str:
    """Mask an existing secret value as abcd...wxyz."""
    cleaned = value.strip()
    if len(cleaned) > 8:
        return f"{cleaned[:4]}...{cleaned[-4:]}"
    if not cleaned:
        return ""
    return "****"


def format_env_value(value: str) -> str:
    """Quote .env value safely when it contains whitespace, #, or quotes."""
    if not value:
        return ""
    needs_quotes = any(ch in value for ch in (" ", "\t", "#", '"', "'"))
    if needs_quotes:
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return value


def get_line_env_value(lines: list[str], key: str) -> str:
    """Return the parsed value for key from .env lines, or empty string."""
    for line in lines:
        parsed = parse_dotenv_line(line)
        if parsed and parsed[0] == key:
            return parsed[1]
    return ""


def set_env_var(lines: list[str], key: str, value: str) -> list[str]:
    """Update or append key=value in .env lines, quoting values with spaces/#."""
    formatted = f"{key}={format_env_value(value)}"
    updated = False
    new_lines: list[str] = []
    for line in lines:
        parsed = parse_dotenv_line(line)
        if parsed and parsed[0] == key:
            new_lines.append(formatted)
            updated = True
        else:
            new_lines.append(line)
    if not updated:
        new_lines.append(formatted)
    return new_lines


def save_env_lines(env_path: Path, lines: list[str]) -> None:
    """Persist .env lines cleanly to disk."""
    env_path.parent.mkdir(parents=True, exist_ok=True)
    content = "\n".join(lines).rstrip("\n") + "\n"
    env_path.write_text(content, encoding="utf-8")


def sync_env_template(env_path: Path, example_path: Optional[Path] = None) -> list[str]:
    """Ensure .env exists and includes any newly added variables from .env.example without overwriting."""
    template = example_path or (REPO_ROOT / ".env.example")
    if not env_path.exists():
        if template.exists():
            shutil.copyfile(template, env_path)
        else:
            env_path.write_text("", encoding="utf-8")
        return env_path.read_text(encoding="utf-8").splitlines()

    existing_lines = env_path.read_text(encoding="utf-8").splitlines()
    existing_keys = {
        parsed[0]
        for line in existing_lines
        if (parsed := parse_dotenv_line(line)) is not None
    }

    if not template.exists():
        return existing_lines

    missing_lines: list[str] = []
    for raw in template.read_text(encoding="utf-8").splitlines():
        parsed = parse_dotenv_line(raw)
        if parsed and parsed[0] not in existing_keys:
            missing_lines.append(raw)
            existing_keys.add(parsed[0])

    if missing_lines:
        merged = list(existing_lines)
        if merged and merged[-1].strip():
            merged.append("")
        merged.append("# --- Added from .env.example ---")
        merged.extend(missing_lines)
        save_env_lines(env_path, merged)
        return merged

    return existing_lines


def list_provider_statuses() -> list[dict]:
    rows = []
    for spec in PROVIDER_SPECS:
        has_val = any(get_env(v) for v in spec.env_vars)
        if spec.id == "semantic_scholar" and get_env("SEMANTIC_SCHOLAR_MODE", "auto").lower() == "key":
            status = "READY" if has_val else "NEEDS_API_KEY"
        elif spec.id == "crossref" and get_env("CROSSREF_MODE", "auto").lower() == "plus":
            status = "READY" if get_env("CROSSREF_PLUS_API_KEY") else "NEEDS_API_KEY"
        elif spec.requires_key:
            status = "READY" if has_val else "NEEDS_API_KEY"
        elif spec.recommends_email:
            status = "READY" if has_val else "NEEDS_EMAIL"
        else:
            status = "READY"
        rows.append(
            {
                "id": spec.id,
                "name": spec.name,
                "tier": spec.tier,
                "status": status,
                "env_vars": list(spec.env_vars),
                "signup_url": spec.signup_url,
            }
        )
    return rows


def _is_valid_email(value: str) -> bool:
    cleaned = value.strip()
    if not cleaned or " " in cleaned or "@" not in cleaned:
        return False
    local, _, domain = cleaned.partition("@")
    if not local or not domain or "." not in domain:
        return False
    if domain.startswith(".") or domain.endswith("."):
        return False
    return is_valid_env_value(cleaned)


def live_test_key(var: str, value: str) -> tuple[PingStatus, str]:
    """Perform a 3-state live ping ('valid', 'invalid', 'unverified') for a credential."""
    cleaned = value.strip()
    if var.endswith("_EMAIL"):
        if _is_valid_email(cleaned):
            return "valid", "Format email valid"
        return "invalid", "Format email tidak valid atau masih placeholder"

    url = ""
    headers = {"User-Agent": "SitakaResearch/1.0"}
    if var == "OPENALEX_API_KEY":
        url = f"https://api.openalex.org/works?per_page=1&api_key={urllib.parse.quote(cleaned)}"
    elif var == "CROSSREF_PLUS_API_KEY":
        url = "https://api.crossref.org/v1/works?rows=1"
        headers["crossref-api-key"] = f"Bearer {cleaned}"
    elif var == "ZENODO_ACCESS_TOKEN":
        url = "https://zenodo.org/api/user/records?size=1"
        headers["Authorization"] = f"Bearer {cleaned}"
    elif var == "SEMANTIC_SCHOLAR_API_KEY":
        url = "https://api.semanticscholar.org/graph/v1/paper/search?query=ai&limit=1"
        headers["x-api-key"] = cleaned
    elif var == "NCBI_API_KEY":
        url = (
            "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
            f"?db=pubmed&term=ai&retmax=1&retmode=json&api_key={urllib.parse.quote(cleaned)}"
        )
    elif var == "CORE_API_KEY":
        url = "https://api.core.ac.uk/v3/search/works?q=ai&limit=1"
        headers["Authorization"] = f"Bearer {cleaned}"
    elif var == "NASA_ADS_API_KEY":
        url = "https://api.scixplorer.org/v1/search/query?q=star&rows=1"
        headers["Authorization"] = f"Bearer {cleaned}"
    elif var == "SCOPUS_API_KEY":
        url = "https://api.elsevier.com/content/search/scopus?query=TITLE(ai)&count=1"
        headers["X-ELS-APIKey"] = cleaned
        headers["Accept"] = "application/json"
    elif var == "SPRINGER_API_KEY":
        url = f"https://api.springernature.com/meta/v2/json?q=ai&p=1&api_key={urllib.parse.quote(cleaned)}"
    elif var == "IEEE_API_KEY":
        url = f"https://ieeexploreapi.ieee.org/api/v1/search/articles?querytext=ai&max_records=1&apikey={urllib.parse.quote(cleaned)}"
    elif var == "SERPAPI_API_KEY":
        url = f"https://serpapi.com/account.json?api_key={urllib.parse.quote(cleaned)}"
    elif var == "WOS_API_KEY":
        url = "https://api.clarivate.com/api/wos?databaseId=WOK&usrQuery=TS=(ai)&count=1&firstRecord=1"
        headers["X-ApiKey"] = cleaned
        headers["Accept"] = "application/json"
    else:
        return "unverified", "Tidak ada endpoint live-check untuk variabel ini"

    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            body_bytes = resp.read()
            if var == "NCBI_API_KEY" and body_bytes:
                body_text = body_bytes.decode("utf-8", errors="replace")
                if "api key invalid" in body_text.lower():
                    return "invalid", "INVALID (NCBI: API key invalid) — cek ulang NCBI_API_KEY Anda"
            return "valid", f"VALID (HTTP {resp.status})"
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            return "invalid", f"INVALID / DITOLAK (HTTP {exc.code}) — cek ulang API Key Anda"
        if var == "NCBI_API_KEY" and exc.code == 400:
            body_text = ""
            try:
                if exc.fp:
                    body_text = exc.read().decode("utf-8", errors="replace")
            except Exception:  # noqa: BLE001
                body_text = ""
            if not body_text:
                body_text = str(exc.reason or "")
            if "api key invalid" in body_text.lower():
                return "invalid", "INVALID (HTTP 400: API key invalid) — cek ulang NCBI_API_KEY Anda"
            try:
                err_json = json.loads(body_text) if body_text else {}
                if "api key invalid" in str(err_json).lower():
                    return "invalid", "INVALID (HTTP 400: API key invalid) — cek ulang NCBI_API_KEY Anda"
            except json.JSONDecodeError:
                pass
        return "unverified", f"Tidak bisa verifikasi penuh (HTTP {exc.code})"
    except Exception as exc:  # noqa: BLE001
        return "unverified", f"Tidak bisa verifikasi ({type(exc).__name__}: {exc})"


def print_status_table() -> None:
    rows = list_provider_statuses()
    total = len(rows)
    print(f"\n=== SITAKA ACADEMIC RESEARCH SUITE — STATUS {total} PROVIDER ===")
    print(f"{'#':>2}  {'Provider':<26} {'Tier':<11} {'Status':<14} {'Env Variable(s)'}")
    print("-" * 88)
    for idx, r in enumerate(rows, start=1):
        env_str = ", ".join(r["env_vars"]) if r["env_vars"] else "-"
        print(f"{idx:>2}. {r['name']:<26} {r['tier']:<11} {r['status']:<14} {env_str}")
    ready = sum(1 for r in rows if r["status"] == "READY")
    print("-" * 88)
    print(f"Aktif: {ready}/{total} provider.\n")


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
        print(f"[OK] {title} ({var}) sudah terisi.")
        return lines

    signup_url = KEY_SIGNUP_URLS.get(var, default_signup_url)
    print(f"\n-> {title} [{tier}]")
    if hint := LOGIN_HINTS.get(var):
        print(f"   Panduan : {hint}")
    print(f"   Link    : {signup_url}")
    if has_valid and reconfigure:
        print(f"   Saat ini: {mask_secret(current)} (tekan Enter untuk mempertahankan)")

    while True:
        val = _read_input(f"   Masukkan {var} ('o'=buka browser, Enter=skip): ")
        if val.lower() == "o":
            opened = webbrowser.open(signup_url)
            if opened:
                print(f"   [Browser dibuka] {signup_url}")
            else:
                print(f"   [Gagal membuka browser] Silakan buka manual: {signup_url}")
            continue
        if not val:
            return lines
        if not is_valid_env_value(val):
            print("   [INVALID] Nilai masih berupa placeholder. Masukkan key asli.")
            continue

        while True:
            status, msg = live_test_key(var, val)
            print(f"   [{status.upper()}] {msg}")
            if status == "valid":
                return set_env_var(lines, var, val)

            decision_raw = _read_input("   Pilihan: [r] coba lagi / [s] tetap simpan / [Enter] lewati: ")
            decision = decision_raw.lower()
            if decision == "r":
                break
            if decision == "s":
                return set_env_var(lines, var, val)
            if len(decision_raw) > 8 and is_valid_env_value(decision_raw):
                val = decision_raw
                print("   [INFO] Mendeteksi key baru yang ditempel — menguji ulang...")
                continue
            print(f"   [DILEWATI] {var} tidak disimpan.")
            return lines


def run_stage_1_email(lines: list[str], env_path: Path, reconfigure: bool) -> list[str]:
    print("\n=== STAGE 1/4: SHARED POLITE-POOL EMAIL ===")
    print("Info: 14 provider gratis langsung jalan tanpa key/email (termasuk DataCite, PLOS, PMC OA, OpenCitations, S2 public, PubMed, Zenodo).")
    print("      Mengisi 1 email mengaktifkan Unpaywall + OpenAlex/Crossref Polite Pool + NCBI = 18/25 provider!")

    existing_emails = {var: get_line_env_value(lines, var) for var in SHARED_EMAIL_VARS}
    all_valid = all(_is_valid_email(v) for v in existing_emails.values())
    if all_valid and not reconfigure:
        sample = next(iter(existing_emails.values()))
        print(f"[OK] Shared email sudah terisi ({sample}) untuk {', '.join(SHARED_EMAIL_VARS)}.")
        return lines

    current_any = next((v for v in existing_emails.values() if _is_valid_email(v)), "")
    if current_any:
        print(f"   Email saat ini: {current_any} (Enter untuk mempertahankan/melengkapi semua 4 var)")

    while True:
        email = _read_input("   Masukkan 1 email akademik/aktif Anda (Enter=pertahankan/lewati): ")
        if not email:
            if current_any:
                for var in SHARED_EMAIL_VARS:
                    if not _is_valid_email(existing_emails.get(var, "")):
                        lines = set_env_var(lines, var, current_any)
            break
        status, msg = live_test_key("OPENALEX_EMAIL", email)
        if status != "valid":
            print(f"   [INVALID] {msg}")
            continue
        for var in SHARED_EMAIL_VARS:
            lines = set_env_var(lines, var, email)
        print(f"   [VALID] Email '{email}' diterapkan ke: {', '.join(SHARED_EMAIL_VARS)}")
        break

    save_env_lines(env_path, lines)
    return lines


def run_stage_2_packages(lines: list[str], env_path: Path, reconfigure: bool) -> list[str]:
    print("\n=== STAGE 2/4: MODE TIER & PAKET API KEY ===")
    print("  [1] Gratis Tanpa Daftar  (18 provider — paksa mode 'free', tanpa API key)")
    print("  [2] + Free Key Pribadi   (21 provider — mode 'balanced', +CORE, NASA ADS/SciX, Scopus Free Dev)")
    print("  [3] + Freemium Key       (23 provider — mode 'full', +SerpAPI 100/bln, Springer Meta)")
    print("  [4] + Email Institusi    (24 provider — mode 'full', +IEEE Xplore & S2 Key [Wajib Email Kampus/Institusi])")
    print("  [5] + Berbayar Penuh     (25 provider — mode 'full', +Web of Science Clarivate [Wajib Lisensi Berbayar])")
    print("  [6] Custom               (pilih provider satu per satu)")
    pkg = _read_input("Pilihan paket [1-6] (default: 2): ") or "2"

    selected_ids: list[str] = []
    if pkg == "1":
        lines = set_env_var(lines, "SITAKA_TIER_MODE", "free")
        print("  Paket [1] dipilih — SITAKA_TIER_MODE=free (18 provider gratis aktif).")
    elif pkg == "2":
        lines = set_env_var(lines, "SITAKA_TIER_MODE", "balanced")
        selected_ids = list(PACKAGE_FREE_KEY_PROVIDERS)
    elif pkg == "3":
        lines = set_env_var(lines, "SITAKA_TIER_MODE", "full")
        selected_ids = list(PACKAGE_FREE_KEY_PROVIDERS + PACKAGE_FREEMIUM_PROVIDERS)
    elif pkg == "4":
        lines = set_env_var(lines, "SITAKA_TIER_MODE", "full")
        print("  [CATATAN] IEEE Xplore & Semantic Scholar Key menolak email pribadi (Gmail/Yahoo).")
        selected_ids = list(
            PACKAGE_FREE_KEY_PROVIDERS + PACKAGE_FREEMIUM_PROVIDERS + PACKAGE_INSTITUTIONAL_PROVIDERS
        )
    elif pkg == "5":
        lines = set_env_var(lines, "SITAKA_TIER_MODE", "full")
        print("  [CATATAN] Termasuk Web of Science (wajib lisensi berbayar Clarivate) & provider wajib email institusi.")
        selected_ids = list(
            PACKAGE_FREE_KEY_PROVIDERS
            + PACKAGE_FREEMIUM_PROVIDERS
            + PACKAGE_INSTITUTIONAL_PROVIDERS
            + PACKAGE_PAID_PROVIDERS
        )
    elif pkg == "6":
        lines = set_env_var(lines, "SITAKA_TIER_MODE", "balanced")
        all_keyed = (
            PACKAGE_FREE_KEY_PROVIDERS
            + PACKAGE_FREEMIUM_PROVIDERS
            + PACKAGE_INSTITUTIONAL_PROVIDERS
            + PACKAGE_PAID_PROVIDERS
        )
        print("\nPilih provider yang ingin dikonfigurasi:")
        for idx, pid in enumerate(all_keyed, start=1):
            spec = PROVIDER_SPECS_BY_ID[pid]
            inst_note = " [EMAIL INSTITUSI]" if spec.requires_institutional_email else ""
            paid_note = " [BERBAYAR]" if spec.access_model == "paid_only" else ""
            print(f"  {idx}. {spec.name} ({', '.join(spec.env_vars)}) [{spec.access_model}]{inst_note}{paid_note}")
        raw_pick = _read_input("Masukkan nomor dipisah koma (mis. 1,2 atau Enter=skip): ")
        for tok in raw_pick.replace(" ", ",").split(","):
            if tok.isdigit():
                i = int(tok)
                if 1 <= i <= len(all_keyed):
                    pid = all_keyed[i - 1]
                    if pid not in selected_ids:
                        selected_ids.append(pid)
    else:
        print(f"  Pilihan '{pkg}' tidak dikenal; memakai paket [2] (SITAKA_TIER_MODE=balanced).")
        lines = set_env_var(lines, "SITAKA_TIER_MODE", "balanced")
        selected_ids = list(PACKAGE_FREE_KEY_PROVIDERS)

    if selected_ids:
        print("\nPanduan: ketik 'o' untuk buka link daftar di browser, atau Enter untuk skip.")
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


def run_stage_3_branches_and_upgrades(lines: list[str], env_path: Path, reconfigure: bool) -> list[str]:
    print("\n=== STAGE 3/4: API CABANG & UPGRADE OPSIONAL ===")

    curr_crossref = get_line_env_value(lines, "CROSSREF_MODE") or "auto"
    print(f"\n-> Crossref Access Mode (saat ini: {curr_crossref})")
    print("   [1] auto   (default — pakai Plus jika ada key, else Polite Pool gratis)")
    print("   [2] polite (paksa gratis Polite Pool via email)")
    print("   [3] plus   (wajib CROSSREF_PLUS_API_KEY berbayar)")
    pick = _read_input("   Pilihan [1-3] (Enter=pertahankan): ")
    if pick == "1":
        lines = set_env_var(lines, "CROSSREF_MODE", "auto")
    elif pick == "2":
        lines = set_env_var(lines, "CROSSREF_MODE", "polite")
    elif pick == "3":
        lines = set_env_var(lines, "CROSSREF_MODE", "plus")

    curr_s2 = get_line_env_value(lines, "SEMANTIC_SCHOLAR_MODE") or "auto"
    print(f"\n-> Semantic Scholar Mode (saat ini: {curr_s2})")
    print("   [1] auto   (default — pakai key jika ada, else public pool gratis)")
    print("   [2] public (paksa public pool gratis tanpa key)")
    print("   [3] key    (wajib SEMANTIC_SCHOLAR_API_KEY untuk kuota dedicated)")
    pick = _read_input("   Pilihan [1-3] (Enter=pertahankan): ")
    if pick == "1":
        lines = set_env_var(lines, "SEMANTIC_SCHOLAR_MODE", "auto")
    elif pick == "2":
        lines = set_env_var(lines, "SEMANTIC_SCHOLAR_MODE", "public")
    elif pick == "3":
        lines = set_env_var(lines, "SEMANTIC_SCHOLAR_MODE", "key")

    if is_valid_env_value(get_line_env_value(lines, "SPRINGER_API_KEY")):
        lines = set_env_var(lines, "SPRINGER_API_MODE", "meta")
        print("\n-> Springer Nature memakai endpoint 'meta' (Free Tier).")
        print("   Catatan: endpoint 'openaccess' butuh entitlement/lisensi khusus (tidak aktif di Free Meta key).")

    if is_valid_env_value(get_line_env_value(lines, "NASA_ADS_API_KEY")):
        curr_ads = get_line_env_value(lines, "NASA_ADS_BASE_URL") or "https://api.scixplorer.org/v1/search/query"
        print(f"\n-> NASA ADS / SciX Endpoint (saat ini: {curr_ads})")
        print("   [1] scixplorer (default — https://api.scixplorer.org/v1/search/query, SSL stabil)")
        print("   [2] adsabs     (legacy mirror — https://api.adsabs.harvard.edu/v1/search/query)")
        pick = _read_input("   Pilihan [1-2] (Enter=pertahankan): ")
        if pick == "1":
            lines = set_env_var(lines, "NASA_ADS_BASE_URL", "https://api.scixplorer.org/v1/search/query")
        elif pick == "2":
            lines = set_env_var(lines, "NASA_ADS_BASE_URL", "adsabs")

    curr_core = get_line_env_value(lines, "CORE_API_ENDPOINT") or "works"
    print(f"\n-> CORE API v3 Endpoint (saat ini: {curr_core})")
    print("   [1] works   (default — /v3/search/works)")
    print("   [2] outputs (dokumen output — /v3/search/outputs/)")
    pick = _read_input("   Pilihan [1-2] (Enter=pertahankan): ")
    if pick == "1":
        lines = set_env_var(lines, "CORE_API_ENDPOINT", "works")
    elif pick == "2":
        lines = set_env_var(lines, "CORE_API_ENDPOINT", "outputs")

    print("\nKey upgrade opsional (Enter untuk lewati cepat):")
    for var, pid in OPTIONAL_UPGRADE_VARS:
        spec = PROVIDER_SPECS_BY_ID[pid]
        lines = _prompt_single_credential(
            lines=lines,
            var=var,
            title=f"{spec.name} (Upgrade Opsional)",
            tier=spec.tier,
            default_signup_url=spec.signup_url,
            reconfigure=reconfigure,
        )
        save_env_lines(env_path, lines)

    save_env_lines(env_path, lines)
    return lines


def safe_merge_mcp_config(
    config_path: Path,
    new_servers: dict[str, dict],
) -> tuple[Path, Optional[Path]]:
    """Atomically merge new_servers into mcpServers in a JSON config, handling 0-byte files and creating backups."""
    backup_path: Optional[Path] = None
    data: dict = {}

    if config_path.exists():
        raw_bytes = config_path.read_bytes()
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        backup_path = config_path.with_name(f"{config_path.name}.bak.{ts}")
        counter = 1
        while backup_path.exists():
            backup_path = config_path.with_name(f"{config_path.name}.bak.{ts}_{counter}")
            counter += 1
        backup_path.write_bytes(raw_bytes)

        raw_text = raw_bytes.decode("utf-8-sig").strip()
        if raw_text:
            parsed = json.loads(raw_text)
            if not isinstance(parsed, dict):
                raise ValueError(f"Expected JSON object in {config_path}")
            data = parsed
    else:
        config_path.parent.mkdir(parents=True, exist_ok=True)

    existing_servers = data.get("mcpServers")
    if existing_servers is None:
        existing_servers = {}
    if not isinstance(existing_servers, dict):
        raise ValueError(f"'mcpServers' in {config_path} must be a JSON object")

    merged_servers = dict(existing_servers)
    merged_servers.update(new_servers)
    data["mcpServers"] = merged_servers

    payload = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=f".{config_path.name}.", suffix=".tmp", dir=str(config_path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, config_path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)

    return config_path, backup_path


def install_pubmed_mcp(target_dir: Optional[Path] = None) -> tuple[Path, Path]:
    """Clone aeghnnsw/pubmed-mcp and install it into an isolated venv."""
    install_dir = target_dir or (Path.home() / ".sitaka" / "mcp-servers" / "pubmed-mcp")
    install_dir.parent.mkdir(parents=True, exist_ok=True)

    if (install_dir / ".git").exists():
        print(f"   Memperbarui pubmed-mcp di {install_dir}...")
        subprocess.run(["git", "-C", str(install_dir), "pull", "--ff-only"], check=False)
    else:
        if install_dir.exists():
            shutil.rmtree(install_dir)
        print(f"   Cloning {PUBMED_MCP_REPO} ke {install_dir}...")
        res = subprocess.run(["git", "clone", PUBMED_MCP_REPO, str(install_dir)], check=False)
        if res.returncode != 0:
            raise RuntimeError(f"git clone pubmed-mcp gagal (exit {res.returncode})")

    venv_dir = install_dir / ".venv"
    venv_python = (
        venv_dir / "Scripts" / "python.exe"
        if os.name == "nt"
        else venv_dir / "bin" / "python"
    )
    if not venv_python.exists():
        print("   Membuat venv terisolasi untuk pubmed-mcp...")
        res = subprocess.run([sys.executable, "-m", "venv", str(venv_dir)], check=False)
        if res.returncode != 0:
            raise RuntimeError(f"Gagal membuat venv pubmed-mcp (exit {res.returncode})")

    req_file = install_dir / "requirements.txt"
    pyproject_file = install_dir / "pyproject.toml"
    if req_file.exists():
        pip_res = subprocess.run([str(venv_python), "-m", "pip", "install", "-r", str(req_file)], check=False)
        if pip_res.returncode == 0:
            # Pin mcp<2 because aeghnnsw/pubmed-mcp imports mcp.server.fastmcp (removed in mcp 2.x).
            pip_res = subprocess.run([str(venv_python), "-m", "pip", "install", "mcp[cli]>=1.4.0,<2"], check=False)
    elif pyproject_file.exists():
        pip_res = subprocess.run([str(venv_python), "-m", "pip", "install", "-e", str(install_dir)], check=False)
    else:
        pip_res = subprocess.run([str(venv_python), "-m", "pip", "install", "mcp[cli]>=1.4.0,<2", "httpx"], check=False)
    if pip_res.returncode != 0:
        raise RuntimeError(f"pip install dependensi pubmed-mcp gagal (exit {pip_res.returncode})")

    server_py = install_dir / "server.py"
    if not server_py.exists():
        candidates = [
            p for p in install_dir.rglob("server.py")
            if ".venv" not in p.parts and "site-packages" not in p.parts
        ]
        if candidates:
            server_py = candidates[0]
    if not server_py.is_file():
        raise FileNotFoundError(f"server.py tidak ditemukan di {install_dir}")

    return venv_python.resolve(), server_py.resolve()


def _print_mcp_prereq_status() -> tuple[bool, bool]:
    has_uv = shutil.which("uv") is not None and shutil.which("uvx") is not None
    has_git = shutil.which("git") is not None
    print(f"   Prasyarat MCP: uv/uvx={'OK' if has_uv else 'TIDAK ADA'} | git={'OK' if has_git else 'TIDAK ADA'}")
    if not has_uv:
        print("   Install uv:")
        if os.name == "nt":
            print("     PowerShell: powershell -ExecutionPolicy ByPass -c \"irm https://astral.sh/uv/install.ps1 | iex\"")
        elif sys.platform == "darwin":
            print("     macOS     : brew install uv")
        else:
            print("     Linux     : curl -LsSf https://astral.sh/uv/install.sh | sh")
    if not has_git:
        print("   Install git:")
        if os.name == "nt":
            print("     Windows   : winget install Git.Git")
        elif sys.platform == "darwin":
            print("     macOS     : xcode-select --install")
        else:
            print("     Linux     : sudo apt install git")
    return has_uv, has_git


def _build_mcp_payloads(
    selected_mcps: list[str],
    env_map: dict[str, str],
    pubmed_paths: Optional[tuple[Path, Path]],
    arxiv_storage: Path,
) -> dict[str, dict]:
    """Build host-agnostic MCP server specs (for Antigravity / Claude JSON)."""
    servers: dict[str, dict] = {}
    for mid in selected_mcps:
        if mid == "pubmed-mcp" and pubmed_paths is not None:
            py_path, srv_path = pubmed_paths
            env_dict = {}
            if env_map.get("NCBI_API_KEY"):
                env_dict["NCBI_API_KEY"] = env_map["NCBI_API_KEY"]
            if env_map.get("NCBI_EMAIL"):
                env_dict["NCBI_EMAIL"] = env_map["NCBI_EMAIL"]
            servers["pubmed-mcp"] = {
                "command": str(py_path),
                "args": [str(srv_path)],
                "env": env_dict,
            }
        elif mid == "arxiv-mcp-server":
            servers["arxiv-mcp-server"] = {
                "command": "uvx",
                "args": ["arxiv-mcp-server", "--storage-path", str(arxiv_storage)],
            }
        elif mid == "paper-search-mcp":
            env_dict = {}
            for k in ("SEMANTIC_SCHOLAR_API_KEY", "CORE_API_KEY", "IEEE_API_KEY"):
                if env_map.get(k):
                    env_dict[k] = env_map[k]
            servers["paper-search-mcp"] = {
                "command": "uvx",
                "args": ["--with", "mcp<2", "paper-search-mcp"],
                "env": env_dict,
            }
        elif mid == "serpapi-mcp":
            key = env_map.get("SERPAPI_API_KEY", "").strip()
            url_key = key if is_valid_env_value(key) else "${SERPAPI_API_KEY}"
            servers["serpapi-mcp"] = {
                "serverUrl": f"https://mcp.serpapi.com/{url_key}/mcp",
            }
    return servers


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


def _configure_hermes_mcp(servers: dict[str, dict], serpapi_key: str) -> None:
    hermes_cli = shutil.which("hermes")
    missing_or_failed = dict(servers)
    if hermes_cli:
        cli_ok = True
        for name, cfg in servers.items():
            if name == "serpapi-mcp":
                if serpapi_key:
                    print(f"   [INFO] Hermes akan meminta konfirmasi auth & paste Bearer token SERPAPI_API_KEY ({mask_secret(serpapi_key)}).")
                cmd = [
                    hermes_cli, "mcp", "add", name,
                    "--url", "https://mcp.serpapi.com/mcp",
                    "--auth", "header",
                ]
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
            missing_or_failed = {n: c for n, c in servers.items() if n not in saved_names}
            if not missing_or_failed:
                print("   [OK] Hermes MCP ditambahkan via 'hermes mcp add'.")
                return
            if len(missing_or_failed) < len(servers):
                added = [n for n in servers if n not in missing_or_failed]
                print(f"   [OK] Hermes MCP ditambahkan via 'hermes mcp add': {', '.join(added)}")
        else:
            saved_names = _hermes_saved_server_names(hermes_cli)
            missing_or_failed = {n: c for n, c in servers.items() if n not in saved_names} or dict(servers)

    print("\n   [Hermes Fallback] Tambahkan snippet berikut ke ~/.hermes/config.yaml (pastikan 'pip install mcp'):")
    print("   mcp_servers:")
    for name, cfg in missing_or_failed.items():
        if name == "serpapi-mcp":
            print("     serpapi-mcp:")
            print("       url: \"https://mcp.serpapi.com/mcp\"")
            print("       headers:")
            print(f"         Authorization: \"Bearer {serpapi_key or '${SERPAPI_API_KEY}'}\"")
        else:
            print(f"     {name}:")
            print(f"       command: \"{cfg['command']}\"")
            print(f"       args: {json.dumps(cfg.get('args', []))}")
            if cfg.get("env"):
                print("       env:")
                for ek, ev in cfg["env"].items():
                    print(f"         {ek}: \"{ev}\"")


def _configure_claude_mcp(servers: dict[str, dict], serpapi_key: str) -> None:
    claude_cli = shutil.which("claude")
    if claude_cli:
        all_ok = True
        for name, cfg in servers.items():
            if name == "serpapi-mcp":
                cmd = [
                    claude_cli, "mcp", "add", "-s", "user", "--transport", "http",
                    name, "https://mcp.serpapi.com/mcp",
                    "--header", f"Authorization: Bearer {serpapi_key or '${SERPAPI_API_KEY}'}",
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
            print("   [OK] Claude Code MCP ditambahkan via 'claude mcp add -s user'.")
            return

    claude_cfg = Path.home() / ".claude.json"
    claude_servers = {}
    for name, cfg in servers.items():
        if name == "serpapi-mcp":
            claude_servers[name] = {
                "type": "http",
                "url": "https://mcp.serpapi.com/mcp",
                "headers": {"Authorization": f"Bearer {serpapi_key or '${SERPAPI_API_KEY}'}"},
            }
        else:
            claude_servers[name] = cfg
    path, bak = safe_merge_mcp_config(claude_cfg, claude_servers)
    print(f"   [OK] Claude Code MCP digabungkan ke {path}" + (f" (backup: {bak})" if bak else ""))


def _configure_codex_mcp(servers: dict[str, dict], serpapi_key: str) -> None:
    codex_cli = shutil.which("codex")
    if codex_cli:
        all_ok = True
        for name, cfg in servers.items():
            if name == "serpapi-mcp":
                cmd = [codex_cli, "mcp", "add", name, "--url", "https://mcp.serpapi.com/mcp"]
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
            print("   [OK] Codex MCP ditambahkan via 'codex mcp add'.")
            if "serpapi-mcp" in servers:
                print("   [Catatan Codex] Tambahkan header otorisasi berikut di ~/.codex/config.toml untuk serpapi-mcp:")
                print("   [mcp_servers.serpapi-mcp.http_headers]")
                print(f'   Authorization = "Bearer {serpapi_key or "${SERPAPI_API_KEY}"}"')
            return

    print("\n   [Codex Fallback] Tambahkan snippet berikut ke ~/.codex/config.toml:")
    for name, cfg in servers.items():
        print(f"   [mcp_servers.{name}]")
        if name == "serpapi-mcp":
            print('   url = "https://mcp.serpapi.com/mcp"')
            print('   [mcp_servers.serpapi-mcp.http_headers]')
            print(f'   Authorization = "Bearer {serpapi_key or "${SERPAPI_API_KEY}"}"')
        else:
            print(f'   command = {json.dumps(cfg["command"])}')
            print(f'   args = {json.dumps(cfg.get("args", []))}')
            if cfg.get("env"):
                print(f"   [mcp_servers.{name}.env]")
                for ek, ev in cfg["env"].items():
                    print(f'   {ek} = {json.dumps(ev)}')


def run_stage_4_mcp(
    lines: list[str],
    default_platforms: list[str],
) -> None:
    print("\n=== STAGE 4/4: MCP AUTO-SETUP & SAFE MERGE ===")
    has_uv, has_git = _print_mcp_prereq_status()

    print("\nPilih MCP Server untuk dipasang:")
    print("  [1] pubmed-mcp        (auto-clone aeghnnsw/pubmed-mcp + venv terisolasi)")
    print("  [2] arxiv-mcp-server  (uvx, storage absolut, butuh Python 3.11+)")
    print("  [3] paper-search-mcp  (uvx, multi-database)")
    print("  [4] serpapi-mcp       (Remote Streamable HTTP untuk Google Scholar)")
    print("  [5] Semua")
    print("  [0] Lewati (default)")
    mcp_pick = _read_input("Pilihan MCP [0-5, pisah koma] (default: 0): ") or "0"

    mcp_map = {
        "1": "pubmed-mcp",
        "2": "arxiv-mcp-server",
        "3": "paper-search-mcp",
        "4": "serpapi-mcp",
    }
    selected_mcps: list[str] = []
    for tok in mcp_pick.replace(" ", ",").split(","):
        tok = tok.strip()
        if not tok or tok == "0":
            continue
        if tok == "5":
            for mid in mcp_map.values():
                if mid not in selected_mcps:
                    selected_mcps.append(mid)
        elif tok in mcp_map:
            mid = mcp_map[tok]
            if mid not in selected_mcps:
                selected_mcps.append(mid)

    if not selected_mcps:
        print("   Stage 4 MCP dilewati.")
        return

    # Host selection
    valid_hosts = ("antigravity", "hermes", "claude", "codex")
    normalized_defaults = [p.lower() for p in default_platforms if p.lower() in valid_hosts]
    if normalized_defaults:
        hosts = normalized_defaults
        print(f"   Target host MCP (dari installer): {', '.join(hosts)}")
    else:
        print("\nPilih host AI Agent tujuan MCP:")
        print("  1. Antigravity (~/.gemini/config/mcp_config.json)")
        print("  2. Hermes")
        print("  3. Claude Code")
        print("  4. Codex")
        print("  5. Semua")
        host_pick = _read_input("Pilihan host [1-5, pisah koma] (default: 1): ") or "1"
        host_map = {"1": "antigravity", "2": "hermes", "3": "claude", "4": "codex"}
        hosts = []
        for tok in host_pick.replace(" ", ",").split(","):
            tok = tok.strip().lower()
            if tok in ("5", "all"):
                hosts = list(valid_hosts)
                break
            if tok in host_map and host_map[tok] not in hosts:
                hosts.append(host_map[tok])
            elif tok in valid_hosts and tok not in hosts:
                hosts.append(tok)

    if not hosts:
        print("   Tidak ada host dipilih; MCP setup dibatalkan.")
        return

    env_map = {
        k: (val if is_valid_env_value(val := get_line_env_value(lines, k)) else "")
        for k in (
            "NCBI_API_KEY",
            "NCBI_EMAIL",
            "SEMANTIC_SCHOLAR_API_KEY",
            "CORE_API_KEY",
            "IEEE_API_KEY",
            "SERPAPI_API_KEY",
        )
    }

    pubmed_paths: Optional[tuple[Path, Path]] = None
    if "pubmed-mcp" in selected_mcps:
        if not has_git:
            print("   [SKIP] pubmed-mcp dilewati karena 'git' tidak ditemukan.")
            selected_mcps = [m for m in selected_mcps if m != "pubmed-mcp"]
        else:
            try:
                pubmed_paths = install_pubmed_mcp()
                print(f"   [OK] pubmed-mcp siap di {pubmed_paths[1]}")
            except Exception as exc:  # noqa: BLE001
                print(f"   [PERINGATAN] Gagal install pubmed-mcp: {exc}")
                selected_mcps = [m for m in selected_mcps if m != "pubmed-mcp"]

    if any(m in selected_mcps for m in ("arxiv-mcp-server", "paper-search-mcp")) and not has_uv:
        print("   [PERINGATAN] 'uv/uvx' belum terpasang — arxiv-mcp-server & paper-search-mcp butuh uvx saat runtime.")

    arxiv_storage = (Path.home() / ".sitaka" / "arxiv_papers").resolve()
    if "arxiv-mcp-server" in selected_mcps:
        arxiv_storage.mkdir(parents=True, exist_ok=True)
        print(f"   [OK] Folder penyimpanan arXiv dibuat: {arxiv_storage}")

    if "serpapi-mcp" in selected_mcps and not is_valid_env_value(env_map.get("SERPAPI_API_KEY")):
        print("   [INFO] SERPAPI_API_KEY belum terisi; serpapi-mcp memakai placeholder ${SERPAPI_API_KEY}.")

    servers = _build_mcp_payloads(selected_mcps, env_map, pubmed_paths, arxiv_storage)
    if not servers:
        print("   Tidak ada MCP server yang siap dikonfigurasi.")
        return

    serpapi_key = env_map.get("SERPAPI_API_KEY", "") if is_valid_env_value(env_map.get("SERPAPI_API_KEY")) else ""

    for host in hosts:
        if host == "antigravity":
            cfg_path = Path.home() / ".gemini" / "config" / "mcp_config.json"
            path, bak = safe_merge_mcp_config(cfg_path, servers)
            print(f"   [OK] Antigravity MCP digabungkan ke {path}" + (f" (backup: {bak})" if bak else ""))
        elif host == "hermes":
            _configure_hermes_mcp(servers, serpapi_key)
        elif host == "claude":
            _configure_claude_mcp(servers, serpapi_key)
        elif host == "codex":
            _configure_codex_mcp(servers, serpapi_key)


def run_interactive(
    env_path: Path,
    reconfigure: bool = False,
    platforms: Optional[list[str]] = None,
) -> None:
    lines = sync_env_template(env_path)
    load_env(env_path, override=True)
    print_status_table()

    lines = run_stage_1_email(lines, env_path, reconfigure=reconfigure)
    lines = run_stage_2_packages(lines, env_path, reconfigure=reconfigure)
    lines = run_stage_3_branches_and_upgrades(lines, env_path, reconfigure=reconfigure)
    run_stage_4_mcp(lines, default_platforms=platforms or [])

    save_env_lines(env_path, lines)
    load_env(env_path, override=True)
    print_status_table()
    print(f"Konfigurasi tersimpan ke: {env_path}")
    if shutil.which("sitaka-research"):
        doctor_cmd = "sitaka-research doctor"
    elif os.name == "nt":
        doctor_cmd = r".\.venv\Scripts\sitaka-research.exe doctor"
    else:
        doctor_cmd = "./.venv/bin/sitaka-research doctor"
    print(f"Jalankan '{doctor_cmd}' kapan saja untuk mengecek status API Key.")


def _parse_platforms(raw_platforms: Optional[list[str]]) -> list[str]:
    if not raw_platforms:
        return []
    parsed: list[str] = []
    for item in raw_platforms:
        for tok in item.replace(",", " ").split():
            cleaned = tok.strip().lower()
            if cleaned and cleaned not in parsed:
                parsed.append(cleaned)
    return parsed


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Sitaka Academic Research Suite 4-Stage Setup Wizard")
    parser.add_argument("--check", action="store_true", help="Tampilkan status provider tanpa prompt")
    parser.add_argument("--reconfigure", action="store_true", help="Izinkan mengganti API key/email yang sudah ada")
    parser.add_argument("--platforms", nargs="*", default=[], help="Host MCP default (antigravity, hermes, claude, codex)")
    parser.add_argument("--env", type=Path, default=REPO_ROOT / ".env", help="Path file .env target")
    args = parser.parse_args(argv)

    load_env(args.env)
    if args.check:
        print_status_table()
        return 0

    run_interactive(
        env_path=args.env,
        reconfigure=args.reconfigure,
        platforms=_parse_platforms(args.platforms),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
