"""Zero-dependency shared backend for the Sitaka 4-stage Setup Wizard (CLI & MCP App)."""

from __future__ import annotations

import atexit
import base64
import datetime
import json
import os
import re
import shlex
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal, Optional

from . import __version__
from .config import (
    BRANCH_MODE_OPTIONS,
    PROVIDER_SPECS,
    get_env,
    get_mode,
    is_valid_env_value,
    load_env,
    parse_dotenv_line,
    redact_secrets,
    resolve_nasa_ads_base_url,
    validate_wos_database_id,
)
from .update_check import check_for_update

REPO_ROOT = Path(__file__).resolve().parents[2]
PACKAGE_ASSETS_DIR = Path(__file__).resolve().parent / "_assets"
PingStatus = Literal["valid", "invalid", "unverified"]

SHARED_EMAIL_VARS: tuple[str, ...] = (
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

ACCESS_MODEL_LABELS: dict[str, str] = {
    "free_no_key": "Free (No Key)",
    "free_personal_key": "Free Key",
    "freemium_key": "Freemium",
    "institutional_email_key": "Inst. Email",
    "paid_only": "Paid Only",
}

OPTIONAL_UPGRADE_VARS: tuple[tuple[str, str], ...] = (
    ("NCBI_API_KEY", "pubmed"),
    ("ZENODO_ACCESS_TOKEN", "zenodo"),
    ("DOAJ_API_KEY", "doaj"),
    ("OPENCITATIONS_ACCESS_TOKEN", "opencitations"),
)

KEY_SIGNUP_URLS: dict[str, str] = {
    "OPENALEX_API_KEY": "https://openalex.org/settings/api-key",
    "CROSSREF_PLUS_API_KEY": "https://manage.crossref.org/keys",
    "NCBI_API_KEY": "https://account.ncbi.nlm.nih.gov/settings/",
    "DOAJ_API_KEY": "https://doaj.org/account/login",
    "OPENAIRE_CLIENT_ID": "https://develop.openaire.eu/apis",
    "OPENAIRE_CLIENT_SECRET": "https://develop.openaire.eu/apis",
    "OPENAIRE_REFRESH_TOKEN": "https://develop.openaire.eu/personal-token",
    "OPENAIRE_ACCESS_TOKEN": "https://develop.openaire.eu/personal-token",
    "OPENCITATIONS_ACCESS_TOKEN": "https://opencitations.net/accesstoken",
    "SCOPUS_INSTTOKEN": "https://dev.elsevier.com/",
}

LOGIN_HINTS: dict[str, str] = {
    "OPENALEX_API_KEY": "Create a free account at openalex.org/settings/api-key -> $1.00/day (10x budget vs anonymous $0.10/day); pay-as-you-go optional.",
    "OPENALEX_EMAIL": "Optional/legacy (OpenAlex deprecated mailto= polite pool in favor of OPENALEX_API_KEY).",
    "CROSSREF_EMAIL": "Enter your active email address for the free Polite Pool.",
    "CROSSREF_PLUS_API_KEY": "For paid Metadata Plus subscribers only (manage.crossref.org/keys). Leave blank if using free tier.",
    "UNPAYWALL_EMAIL": "Enter your active email address (required, free without registration).",
    "NCBI_EMAIL": "Email address for NCBI E-utilities & pubmed-mcp compliance.",
    "ZENODO_ACCESS_TOKEN": "Sign in to Zenodo -> New Token (optional; increases page limit 25 -> 100/page).",
    "DOAJ_API_KEY": "For journal publishers uploading metadata to DOAJ only (My Account -> Settings). Search is free without a key.",
    "OPENAIRE_CLIENT_ID": "Complete Personal Info at develop.openaire.eu/personal-info, then create a Registered Service (Basic) at develop.openaire.eu/apis.",
    "OPENAIRE_CLIENT_SECRET": "Client Secret from your OpenAIRE Registered Service (Basic) for 7,200 req/hr access.",
    "OPENAIRE_REFRESH_TOKEN": "Click 'Get a refresh Token' at develop.openaire.eu/personal-token (valid 1 month; 7,200 req/hr).",
    "OPENAIRE_ACCESS_TOKEN": "Personal Access Token from develop.openaire.eu/personal-token (valid 1 hour; 7,200 req/hr).",
    "SEMANTIC_SCHOLAR_API_KEY": "Public pool is free without a key (auto/public mode); dedicated 1 RPS keys prioritize institutional/research/non-profit emails.",
    "NCBI_API_KEY": "Sign in at ncbi.nlm.nih.gov/account -> Account Settings -> API Key Management (optional, 3 -> 10 req/s).",
    "CORE_API_KEY": "Free Personal Key at core.ac.uk/services/api (1,000 tokens/day + 25/min + full-text).",
    "NASA_ADS_API_KEY": "Sign in to SciX / NASA ADS (scixplorer.org / ui.adsabs.harvard.edu, NOT api.nasa.gov) -> Settings -> API Token (5,000/day free).",
    "SCOPUS_API_KEY": "Free Dev Key: dev.elsevier.com -> My API Key (20k req/7 days, STANDARD view; COMPLETE view needs campus IP or SCOPUS_INSTTOKEN).",
    "SCOPUS_INSTTOKEN": "Optional Elsevier institutional token for COMPLETE view (full abstracts/affiliations off-campus).",
    "SPRINGER_API_KEY": "Freemium: register for the free Basic Plan at dev.springernature.com (500 hits/day for Meta v2 & Open Access API).",
    "IEEE_API_KEY": "REQUIRES ORGANIZATION EMAIL & URL (manual review 8am-5pm ET Mon-Fri): register at developer.ieee.org.",
    "SERPAPI_API_KEY": "Freemium: sign up at serpapi.com (Free Plan: 250 free searches/month) -> Dashboard -> API Key.",
    "WOS_API_KEY": "WoS Expanded requires a paid Clarivate license; WoS Starter API Free Trial (50 req/day) is available at developer.clarivate.com/apis/wos-starter.",
    "WOS_DATABASE_ID": "Optional WoS databaseId (e.g., WOK, WOS, MEDLINE, BIOSIS, SCIELO; defaults to WOK in expanded mode or WOS in starter mode).",
    "OPENCITATIONS_ACCESS_TOKEN": "Free 180 req/min without a token; optional free token via email at opencitations.net/accesstoken.",
}

PUBMED_MCP_REPO = "https://github.com/aeghnnsw/pubmed-mcp.git"
PUBMED_MCP_COMMIT = "2854013e7443ea80d0f074214fcec022283a21ce"
MENDELEY_MCP_SPEC = "mendeley-mcp==0.9.0"

MCP_TEMPLATE_FILES: dict[str, str] = {
    "pubmed-mcp": "pubmed-mcp.json",
    "arxiv-mcp-server": "arxiv-mcp.json",
    "paper-search-mcp": "paper-search-mcp.json",
    "serpapi-mcp": "serpapi-mcp.json",
    "openalex-mcp": "openalex-mcp.json",
    "hal-mcp": "hal-mcp.json",
    "scix-mcp": "scix-mcp.json",
    "sitaka-mcp": "sitaka-mcp.json",
    "shamela-mcp": "shamela-mcp.json",
    "mendeley-mcp": "mendeley-mcp.json",
}

MCP_DESCRIPTIONS: dict[str, str] = {
    "sitaka-mcp": "Built-in zero-dependency stdio server (all 25 providers + SUPP.AI + Shamela + Setup Wizard UI)",
    "pubmed-mcp": "Auto-clone aeghnnsw/pubmed-mcp + isolated venv (PubMed / PMC OA PDF)",
    "arxiv-mcp-server": "uvx stdio with absolute storage path (arXiv PDF download/read, Python 3.11+)",
    "paper-search-mcp": "uvx multi-database academic search",
    "serpapi-mcp": "Official SerpAPI Remote Streamable HTTP (Google Scholar)",
    "openalex-mcp": "Official OpenAlex Remote Streamable HTTP + OAuth 2.1",
    "hal-mcp": "Official CCSD HAL Remote Streamable HTTP (free, no auth)",
    "scix-mcp": "Official adsabs/scix-mcp via npx (NASA ADS/SciX, requires Node.js)",
    "shamela-mcp": "Official Maktabah Shamela Remote Streamable HTTP (8,000+ classical Arabic & Islamic texts)",
    "mendeley-mcp": "Isolated venv for pallaprolus/mendeley-mcp (personal Mendeley library, requires a separate OAuth login)",
}

HOST_CONFIG_TARGETS: dict[str, str] = {
    "antigravity": "~/.gemini/config/mcp_config.json",
    "hermes": "hermes mcp add / ~/.hermes/config.yaml",
    "claude": "claude mcp add -s user / ~/.claude.json",
    "codex": "codex mcp add / ~/.codex/config.toml",
    "cursor": "~/.cursor/mcp.json",
    "windsurf": "~/.codeium/windsurf/mcp_config.json",
    "gemini": "~/.gemini/settings.json",
    "opencode": "~/.config/opencode/opencode.json",
    "copilot": "~/.copilot/mcp-config.json",
}

VALID_HOSTS: tuple[str, ...] = tuple(HOST_CONFIG_TARGETS.keys())

SKILL_ASSET_DIRS: tuple[str, ...] = ("skills", "gsd", "mcp", "docs")
LEGACY_SKILL_ASSET_DIRS: tuple[str, ...] = ("workflows", "agents")
TOP_LEVEL_SKILLS: tuple[str, ...] = (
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

ALLOWED_ENV_KEYS: frozenset[str] = frozenset(
    {
        *SHARED_EMAIL_VARS,
        *BRANCH_MODE_OPTIONS.keys(),
        "NASA_ADS_BASE_URL",
        "OPENALEX_API_KEY",
        "OPENALEX_EMAIL",
        "CROSSREF_PLUS_API_KEY",
        "NCBI_API_KEY",
        "ZENODO_ACCESS_TOKEN",
        "DOAJ_API_KEY",
        "OPENAIRE_CLIENT_ID",
        "OPENAIRE_CLIENT_SECRET",
        "OPENAIRE_REFRESH_TOKEN",
        "OPENAIRE_ACCESS_TOKEN",
        "SEMANTIC_SCHOLAR_API_KEY",
        "CORE_API_KEY",
        "NASA_ADS_API_KEY",
        "SCOPUS_API_KEY",
        "SCOPUS_INSTTOKEN",
        "SPRINGER_API_KEY",
        "IEEE_API_KEY",
        "SERPAPI_API_KEY",
        "WOS_API_KEY",
        "WOS_DATABASE_ID",
        "OPENCITATIONS_ACCESS_TOKEN",
        "SUPP_AI_DATA_DIR",
    }
)


def resolve_assets_root(repo_root: Optional[Path] = None) -> Path:
    """Resolve the Sitaka assets directory (explicit root, repo checkout, or bundled wheel _assets)."""
    if repo_root is not None:
        return repo_root
    if (REPO_ROOT / "SKILL.md").is_file() or (REPO_ROOT / ".env.example").is_file():
        return REPO_ROOT
    if PACKAGE_ASSETS_DIR.is_dir():
        return PACKAGE_ASSETS_DIR
    return REPO_ROOT


def default_env_path() -> Path:
    """Resolve the canonical Sitaka .env path without picking an unrelated CWD .env."""
    home_cfg = Path.home() / ".config" / "sitaka-research" / ".env"
    repo_env = REPO_ROOT / ".env"
    try:
        cwd_is_repo = Path.cwd().resolve() == REPO_ROOT.resolve()
    except OSError:
        cwd_is_repo = False

    if cwd_is_repo and repo_env.is_file():
        return repo_env
    if home_cfg.is_file():
        return home_cfg
    if repo_env.is_file():
        return repo_env
    if (REPO_ROOT / ".env.example").is_file():
        return repo_env
    return home_cfg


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


def _sanitize_error_text(text: str, *secrets: str) -> str:
    """Redact raw, URL-encoded, and active secret values from error strings before returning."""
    return redact_secrets(text, *secrets)


def set_env_var(lines: list[str], key: str, value: str) -> list[str]:
    """Update or append key=value in .env lines, deduplicating repeated keys and quoting spaces/#."""
    formatted = f"{key}={format_env_value(value)}"
    updated = False
    new_lines: list[str] = []
    for line in lines:
        parsed = parse_dotenv_line(line)
        if parsed and parsed[0] == key:
            if not updated:
                new_lines.append(formatted)
                updated = True
        else:
            new_lines.append(line)
    if not updated:
        new_lines.append(formatted)
    return new_lines


def _write_private_bytes(target_path: Path, raw_bytes: bytes) -> None:
    """Atomically write raw bytes to target_path and apply 0600 permissions on POSIX."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target_path.name}.", suffix=".tmp", dir=str(target_path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(raw_bytes)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, target_path)
        if os.name != "nt":
            try:
                os.chmod(target_path, 0o600)
            except OSError:
                pass
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


def save_env_lines(env_path: Path, lines: list[str]) -> None:
    """Atomically persist .env lines to disk and apply 0600 permissions on POSIX."""
    content = "\n".join(lines).rstrip("\n") + "\n"
    _write_private_bytes(env_path, content.encode("utf-8"))


def sync_env_template(env_path: Path, example_path: Optional[Path] = None) -> list[str]:
    """Ensure .env exists and includes any newly added variables from .env.example without overwriting."""
    template = example_path or (resolve_assets_root() / ".env.example")
    if not env_path.exists():
        raw_bytes = template.read_bytes() if template.exists() else b""
        _write_private_bytes(env_path, raw_bytes)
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
        merged.append("# Added from .env.example")
        merged.extend(missing_lines)
        save_env_lines(env_path, merged)
        return merged

    return existing_lines


def summarize_provider_categories() -> dict[str, list]:
    """Group all PROVIDER_SPECS dynamically by access_model and paid_branches."""
    groups: dict[str, list] = {
        "free_no_key": [],
        "free_personal_key": [],
        "freemium_key": [],
        "institutional_email_key": [],
        "paid_only": [],
        "with_paid_branches": [],
        "institutional_priority": [],
    }
    for spec in PROVIDER_SPECS:
        groups.setdefault(spec.access_model, []).append(spec)
        if spec.paid_branches:
            groups["with_paid_branches"].append(spec)
        if spec.requires_institutional_email:
            groups["institutional_priority"].append(spec)
    return groups


def _format_access_label(row: dict) -> str:
    label = ACCESS_MODEL_LABELS.get(row["access_model"], row["access_model"])
    if row.get("requires_institutional_email") and row["access_model"] != "institutional_email_key":
        label += " (Inst.)"
    elif row.get("paid_branches") and row["access_model"] != "paid_only":
        label += " +Paid"
    return label


def list_provider_statuses() -> list[dict]:
    rows = []
    for spec in PROVIDER_SPECS:
        has_val = any(get_env(v) for v in spec.env_vars)
        if spec.id == "semantic_scholar" and get_mode("SEMANTIC_SCHOLAR_MODE") == "key":
            status = "READY" if has_val else "NEEDS_API_KEY"
        elif spec.id == "crossref":
            cr_mode = get_mode("CROSSREF_MODE")
            if cr_mode == "plus":
                status = "READY" if get_env("CROSSREF_PLUS_API_KEY") else "NEEDS_API_KEY"
            elif cr_mode == "polite":
                status = "READY" if get_env("CROSSREF_EMAIL") else "NEEDS_EMAIL"
            else:
                status = "READY" if has_val else "NEEDS_EMAIL"
        elif spec.requires_key:
            status = "READY" if has_val else "NEEDS_API_KEY"
        elif spec.recommends_email:
            status = "READY" if has_val else "NEEDS_EMAIL"
        else:
            status = "READY"
        row = {
            "id": spec.id,
            "name": spec.name,
            "tier": spec.tier,
            "access_model": spec.access_model,
            "requires_institutional_email": spec.requires_institutional_email,
            "paid_branches": list(spec.paid_branches),
            "status": status,
            "env_vars": list(spec.env_vars),
            "signup_url": spec.signup_url,
        }
        row["access_label"] = _format_access_label(row)
        rows.append(row)
    return rows


def get_saved_env_value(var: str, env_path: Optional[Path] = None) -> str:
    """Return a valid saved credential value from .env (or active process env), never empty placeholders."""
    target_env = env_path or default_env_path()
    if target_env.is_file():
        lines = target_env.read_text(encoding="utf-8").splitlines()
        raw = get_line_env_value(lines, var)
        is_ok = _is_valid_email(raw) if var.endswith("_EMAIL") else is_valid_env_value(raw)
        if is_ok:
            return raw.strip()
    env_val = get_env(var)
    if env_val:
        is_ok = _is_valid_email(env_val) if var.endswith("_EMAIL") else is_valid_env_value(env_val)
        if is_ok:
            return env_val.strip()
    return ""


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
            return "valid", "Valid email format"
        return "invalid", "Invalid email format or placeholder value"
    if var == "SCOPUS_INSTTOKEN":
        if is_valid_env_value(cleaned):
            return "valid", "Saved (institutional token is verified at Scopus query time)"
        return "invalid", "Invalid or placeholder SCOPUS_INSTTOKEN value"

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
    elif var == "DOAJ_API_KEY":
        url = f"https://doaj.org/api/search/applications/test?api_key={urllib.parse.quote(cleaned)}"
    elif var == "OPENAIRE_ACCESS_TOKEN":
        url = "https://api.openaire.eu/graph/v2/researchProducts?pageSize=1"
        headers["Authorization"] = f"Bearer {cleaned}"
    elif var == "OPENAIRE_REFRESH_TOKEN":
        url = (
            "https://services.openaire.eu/uoa-user-management/api/users/getAccessToken"
            f"?refreshToken={urllib.parse.quote(cleaned)}"
        )
    elif var == "SEMANTIC_SCHOLAR_API_KEY":
        url = "https://api.semanticscholar.org/graph/v1/paper/search?query=ai&limit=1"
        headers["x-api-key"] = cleaned
    elif var == "NCBI_API_KEY":
        url = (
            "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
            f"?db=pubmed&term=ai&retmax=1&retmode=json&api_key={urllib.parse.quote(cleaned)}"
        )
    elif var == "CORE_API_KEY":
        url = "https://api.core.ac.uk/v3/search/works/?q=ai&limit=1"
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
    elif var == "OPENCITATIONS_ACCESS_TOKEN":
        url = "https://api.opencitations.net/meta/v1/metadata/doi:10.1007/s11192-019-03217-6"
        headers["authorization"] = cleaned
    else:
        return "unverified", "No live-check endpoint configured for this variable"

    req = urllib.request.Request(url, headers=headers)
    req_timeout = 20 if var == "ZENODO_ACCESS_TOKEN" else 10
    try:
        with urllib.request.urlopen(req, timeout=req_timeout) as resp:
            body_bytes = resp.read()
            if var == "NCBI_API_KEY" and body_bytes:
                body_text = body_bytes.decode("utf-8", errors="replace")
                if "api key invalid" in body_text.lower():
                    return "invalid", "INVALID (NCBI: API key invalid): please double-check your NCBI_API_KEY"
            return "valid", f"VALID (HTTP {resp.status})"
    except urllib.error.HTTPError as exc:
        if var == "WOS_API_KEY" and exc.code in (401, 403):
            starter_req = urllib.request.Request(
                "https://api.clarivate.com/apis/wos-starter/v1/documents?db=WOS&q=TS%3D(ai)&limit=1&page=1",
                headers=headers,
            )
            try:
                with urllib.request.urlopen(starter_req, timeout=req_timeout) as starter_resp:
                    return "valid", f"VALID (WoS Starter API HTTP {starter_resp.status})"
            except urllib.error.HTTPError as starter_exc:
                if starter_exc.code in (401, 403):
                    return "invalid", f"INVALID / REJECTED (HTTP {starter_exc.code}): please double-check your WOS_API_KEY"
                return "unverified", f"Could not verify Starter API (HTTP {starter_exc.code})"
            except Exception as starter_err:  # noqa: BLE001
                safe_err = _sanitize_error_text(str(starter_err), cleaned)
                return "unverified", f"Could not verify Starter API ({type(starter_err).__name__}: {safe_err})"
        if exc.code in (401, 403) or (var == "OPENAIRE_REFRESH_TOKEN" and exc.code == 400):
            return "invalid", f"INVALID / REJECTED (HTTP {exc.code}): please double-check your API Key"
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
                return "invalid", "INVALID (HTTP 400: API key invalid): please double-check your NCBI_API_KEY"
            try:
                err_json = json.loads(body_text) if body_text else {}
                if "api key invalid" in str(err_json).lower():
                    return "invalid", "INVALID (HTTP 400: API key invalid): please double-check your NCBI_API_KEY"
            except json.JSONDecodeError:
                pass
        return "unverified", f"Could not fully verify (HTTP {exc.code})"
    except Exception as exc:  # noqa: BLE001
        safe_err = _sanitize_error_text(str(exc), cleaned)
        return "unverified", f"Could not verify ({type(exc).__name__}: {safe_err})"


def live_test_openaire_client_credentials(client_id: str, client_secret: str) -> tuple[PingStatus, str]:
    """Verify OpenAIRE Registered Service Basic credentials against the Keycloak OIDC endpoint."""
    raw = f"{client_id.strip()}:{client_secret.strip()}".encode("utf-8")
    headers = {
        "User-Agent": "SitakaResearch/1.0",
        "Authorization": f"Basic {base64.b64encode(raw).decode('ascii')}",
        "Content-Type": "application/x-www-form-urlencoded",
    }
    req = urllib.request.Request(
        "https://aai.openaire.eu/auth/realms/openaire/protocol/openid-connect/token",
        data=b"grant_type=client_credentials",
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return "valid", f"VALID (HTTP {resp.status})"
    except urllib.error.HTTPError as exc:
        if exc.code in (400, 401, 403):
            return "invalid", f"INVALID / REJECTED (HTTP {exc.code}): please double-check CLIENT_ID/CLIENT_SECRET"
        return "unverified", f"Could not fully verify (HTTP {exc.code})"
    except Exception as exc:  # noqa: BLE001
        safe_err = _sanitize_error_text(str(exc), client_id, client_secret)
        return "unverified", f"Could not verify ({type(exc).__name__}: {safe_err})"


def _backup_config(config_path: Path, raw_bytes: bytes) -> Path:
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup_path = config_path.with_name(f"{config_path.name}.bak.{ts}")
    counter = 1
    while backup_path.exists():
        backup_path = config_path.with_name(f"{config_path.name}.bak.{ts}_{counter}")
        counter += 1
    _write_private_bytes(backup_path, raw_bytes)
    return backup_path


def _write_json_atomic(config_path: Path, data: dict) -> None:
    payload = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=f".{config_path.name}.", suffix=".tmp", dir=str(config_path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, config_path)
        if os.name != "nt":
            try:
                os.chmod(config_path, 0o600)
            except OSError:
                pass
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


def safe_merge_mcp_config(
    config_path: Path,
    new_servers: dict[str, dict],
    root_key: str = "mcpServers",
) -> tuple[Path, Optional[Path]]:
    """Atomically merge new_servers into root_key in a JSON config, handling 0-byte files and creating backups."""
    backup_path: Optional[Path] = None
    data: dict = {}

    if config_path.exists():
        raw_bytes = config_path.read_bytes()
        backup_path = _backup_config(config_path, raw_bytes)
        raw_text = raw_bytes.decode("utf-8-sig").strip()
        if raw_text:
            parsed = json.loads(raw_text)
            if not isinstance(parsed, dict):
                raise ValueError(f"Expected JSON object in {config_path}")
            data = parsed
    else:
        config_path.parent.mkdir(parents=True, exist_ok=True)

    existing_servers = data.get(root_key)
    if existing_servers is None:
        existing_servers = {}
    if not isinstance(existing_servers, dict):
        raise ValueError(f"'{root_key}' in {config_path} must be a JSON object")

    merged_servers = dict(existing_servers)
    merged_servers.update(new_servers)
    data[root_key] = merged_servers
    _write_json_atomic(config_path, data)
    return config_path, backup_path


def remove_mcp_entries(
    config_path: Path,
    names: list[str],
    root_key: str = "mcpServers",
    *,
    dry_run: bool = False,
) -> tuple[list[str], Optional[Path]]:
    """Atomically drop only the named servers from a JSON config; writes nothing on dry_run or when none are present."""
    if not config_path.is_file():
        return [], None
    raw_bytes = config_path.read_bytes()
    raw_text = raw_bytes.decode("utf-8-sig").strip()
    data = json.loads(raw_text) if raw_text else {}
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in {config_path}")
    servers = data.get(root_key) or {}
    if not isinstance(servers, dict):
        raise ValueError(f"'{root_key}' in {config_path} must be a JSON object")
    removed = [n for n in names if n in servers]
    if dry_run or not removed:
        return removed, None
    backup_path = _backup_config(config_path, raw_bytes)
    data[root_key] = {k: v for k, v in servers.items() if k not in removed}
    _write_json_atomic(config_path, data)
    return removed, backup_path


def _run_pubmed_cmd(cmd: list[str], *, quiet: bool) -> Any:
    """Run a setup subprocess, capturing output when quiet=True to avoid polluting stdio MCP transports."""
    if quiet:
        return subprocess.run(
            cmd,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
    return subprocess.run(cmd, check=False)


def _format_quiet_stderr(res: object) -> str:
    """Return a concise, secret-redacted suffix from up to the last 3 non-empty stderr lines."""
    raw_stderr = getattr(res, "stderr", "") or ""
    if isinstance(raw_stderr, bytes):
        raw_stderr = raw_stderr.decode("utf-8", errors="replace")
    lines = [line.strip() for line in str(raw_stderr).splitlines() if line.strip()]
    if not lines:
        return ""
    tail = redact_secrets(" | ".join(lines[-3:]))
    return f": {tail}" if tail else ""


def _venv_has_dist(venv_dir: Path, dist_glob: str) -> bool:
    """Return True when an isolated venv already contains a matching dist-info directory."""
    return any(venv_dir.glob(f"Lib/site-packages/{dist_glob}")) or any(
        venv_dir.glob(f"lib/python*/site-packages/{dist_glob}")
    )


def _find_pubmed_server_py(install_dir: Path) -> Optional[Path]:
    server_py = install_dir / "server.py"
    if server_py.is_file():
        return server_py
    candidates = [
        p
        for p in install_dir.rglob("server.py")
        if ".venv" not in p.parts and "site-packages" not in p.parts and p.is_file()
    ]
    return candidates[0] if candidates else None


def install_pubmed_mcp(target_dir: Optional[Path] = None, *, quiet: bool = False) -> tuple[Path, Path]:
    """Clone aeghnnsw/pubmed-mcp and install it into an isolated venv."""
    install_dir = target_dir or (Path.home() / ".sitaka" / "mcp-servers" / "pubmed-mcp")
    install_dir.parent.mkdir(parents=True, exist_ok=True)
    venv_dir = install_dir / ".venv"
    venv_python = (
        venv_dir / "Scripts" / "python.exe"
        if os.name == "nt"
        else venv_dir / "bin" / "python"
    )

    if (install_dir / ".git").exists() and venv_python.is_file() and _venv_has_dist(venv_dir, "mcp-*.dist-info"):
        existing_server = _find_pubmed_server_py(install_dir)
        if existing_server is not None:
            head_res = subprocess.run(
                ["git", "-C", str(install_dir), "rev-parse", "HEAD"],
                check=False,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            if head_res.returncode == 0 and (head_res.stdout or "").strip().lower() == PUBMED_MCP_COMMIT.lower():
                return venv_python.resolve(), existing_server.resolve()

    if (install_dir / ".git").exists():
        fetch_res = _run_pubmed_cmd(
            ["git", "-C", str(install_dir), "fetch", "--depth", "1", "origin", PUBMED_MCP_COMMIT],
            quiet=quiet,
        )
        if fetch_res.returncode != 0:
            fetch_res = _run_pubmed_cmd(["git", "-C", str(install_dir), "fetch", "origin"], quiet=quiet)
            if fetch_res.returncode != 0:
                detail = _format_quiet_stderr(fetch_res) if quiet else ""
                raise RuntimeError(f"git fetch pubmed-mcp failed (exit {fetch_res.returncode}){detail}")
        co_res = _run_pubmed_cmd(
            ["git", "-C", str(install_dir), "checkout", "--detach", PUBMED_MCP_COMMIT],
            quiet=quiet,
        )
        if co_res.returncode != 0:
            detail = _format_quiet_stderr(co_res) if quiet else ""
            raise RuntimeError(f"git checkout pubmed-mcp failed (exit {co_res.returncode}){detail}")
    else:
        if install_dir.exists():
            shutil.rmtree(install_dir)
        res = _run_pubmed_cmd(
            ["git", "clone", "--no-checkout", PUBMED_MCP_REPO, str(install_dir)],
            quiet=quiet,
        )
        if res.returncode != 0:
            detail = _format_quiet_stderr(res) if quiet else ""
            raise RuntimeError(f"git clone pubmed-mcp failed (exit {res.returncode}){detail}")
        co_res = _run_pubmed_cmd(
            ["git", "-C", str(install_dir), "checkout", "--detach", PUBMED_MCP_COMMIT],
            quiet=quiet,
        )
        if co_res.returncode != 0:
            detail = _format_quiet_stderr(co_res) if quiet else ""
            raise RuntimeError(f"git checkout pubmed-mcp failed (exit {co_res.returncode}){detail}")

    head_res = subprocess.run(
        ["git", "-C", str(install_dir), "rev-parse", "HEAD"],
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    actual_commit = (getattr(head_res, "stdout", "") or "").strip().lower()
    if head_res.returncode != 0 or actual_commit != PUBMED_MCP_COMMIT.lower():
        raise RuntimeError(
            f"pubmed-mcp commit verification failed: expected {PUBMED_MCP_COMMIT}, got {actual_commit or '<unknown>'}"
        )

    venv_dir = install_dir / ".venv"
    venv_python = (
        venv_dir / "Scripts" / "python.exe"
        if os.name == "nt"
        else venv_dir / "bin" / "python"
    )
    if not venv_python.exists():
        res = _run_pubmed_cmd([sys.executable, "-m", "venv", str(venv_dir)], quiet=quiet)
        if res.returncode != 0:
            detail = _format_quiet_stderr(res) if quiet else ""
            raise RuntimeError(f"Failed to create pubmed-mcp venv (exit {res.returncode}){detail}")

    req_file = install_dir / "requirements.txt"
    pyproject_file = install_dir / "pyproject.toml"
    if req_file.exists():
        pip_res = _run_pubmed_cmd([str(venv_python), "-m", "pip", "install", "-r", str(req_file)], quiet=quiet)
        if pip_res.returncode == 0:
            pip_res = _run_pubmed_cmd([str(venv_python), "-m", "pip", "install", "mcp[cli]>=1.4.0,<2"], quiet=quiet)
    elif pyproject_file.exists():
        pip_res = _run_pubmed_cmd([str(venv_python), "-m", "pip", "install", "-e", str(install_dir)], quiet=quiet)
    else:
        pip_res = _run_pubmed_cmd([str(venv_python), "-m", "pip", "install", "mcp[cli]>=1.4.0,<2", "httpx"], quiet=quiet)
    if pip_res.returncode != 0:
        detail = _format_quiet_stderr(pip_res) if quiet else ""
        raise RuntimeError(f"pip install pubmed-mcp dependencies failed (exit {pip_res.returncode}){detail}")

    server_py = install_dir / "server.py"
    if not server_py.exists():
        candidates = [
            p for p in install_dir.rglob("server.py")
            if ".venv" not in p.parts and "site-packages" not in p.parts
        ]
        if candidates:
            server_py = candidates[0]
    if not server_py.is_file():
        raise FileNotFoundError(f"server.py not found in {install_dir}")

    return venv_python.resolve(), server_py.resolve()


def mendeley_mcp_paths(target_dir: Optional[Path] = None) -> tuple[Path, Path]:
    """Return the expected (mendeley-mcp, mendeley-auth) executables inside the isolated venv."""
    venv_dir = (target_dir or (Path.home() / ".sitaka" / "mcp-servers" / "mendeley-mcp")) / ".venv"
    if os.name == "nt":
        return venv_dir / "Scripts" / "mendeley-mcp.exe", venv_dir / "Scripts" / "mendeley-auth.exe"
    return venv_dir / "bin" / "mendeley-mcp", venv_dir / "bin" / "mendeley-auth"


def install_mendeley_mcp(target_dir: Optional[Path] = None, *, quiet: bool = False) -> tuple[Path, Path]:
    """Install the pinned mendeley-mcp into an isolated venv (it needs mcp>=2, unlike pubmed-mcp). Never logs in."""
    server_bin, auth_bin = mendeley_mcp_paths(target_dir)
    venv_dir = server_bin.parent.parent
    venv_python = server_bin.with_name("python.exe" if os.name == "nt" else "python")
    pinned_ver = MENDELEY_MCP_SPEC.partition("==")[2].strip()
    if (
        server_bin.is_file()
        and auth_bin.is_file()
        and pinned_ver
        and _venv_has_dist(venv_dir, f"mendeley_mcp-{pinned_ver}.dist-info")
    ):
        return server_bin, auth_bin
    if not venv_python.exists():
        venv_dir.parent.mkdir(parents=True, exist_ok=True)
        res = _run_pubmed_cmd([sys.executable, "-m", "venv", str(venv_dir)], quiet=quiet)
        if res.returncode != 0:
            detail = _format_quiet_stderr(res) if quiet else ""
            raise RuntimeError(f"Failed to create mendeley-mcp venv (exit {res.returncode}){detail}")
    res = _run_pubmed_cmd([str(venv_python), "-m", "pip", "install", MENDELEY_MCP_SPEC], quiet=quiet)
    if res.returncode != 0:
        detail = _format_quiet_stderr(res) if quiet else ""
        raise RuntimeError(f"pip install {MENDELEY_MCP_SPEC} failed (exit {res.returncode}){detail}")
    for path in (server_bin, auth_bin):
        if not path.is_file():
            raise FileNotFoundError(f"{path.name} not found in {path.parent}")
    return server_bin, auth_bin


def find_mendeley_auth() -> Optional[Path]:
    """Return an installed mendeley-auth: Sitaka's isolated copy, else the user's own uv/pipx install."""
    isolated = mendeley_mcp_paths()[1]
    # Fixed locations only: a PATH search would also look in the current folder on Windows.
    return next((p for p in (isolated, Path.home() / ".local" / "bin" / isolated.name) if p.is_file()), None)


def _relative_to_home_posix(path: Path) -> Optional[str]:
    """Return a POSIX relative path when `path` lives inside the user's home directory."""
    try:
        return path.resolve().relative_to(Path.home().resolve()).as_posix()
    except ValueError:
        return None


def mendeley_login_command(auth_bin: Optional[Path] = None) -> str:
    """Return the copy-ready login command for the user's shell (PowerShell needs the call operator)."""
    quoted = f'"{auth_bin or find_mendeley_auth() or mendeley_mcp_paths()[1]}" login'
    return f"& {quoted}" if os.name == "nt" else quoted


MENDELEY_LOGIN_PORT = 8585
MENDELEY_LOGIN_TIMEOUT_SECONDS = 600
_mendeley_login_lock = threading.Lock()
_mendeley_login: dict[str, Any] = {}


def start_mendeley_login(client_id: str, client_secret: str) -> dict[str, Any]:
    """Start the browser login in the background. The secret goes only to the child environment, never to disk or logs."""
    client_id, client_secret = client_id.strip(), client_secret.strip()
    if not re.fullmatch(r"[0-9]{1,20}", client_id):
        return _mendeley_login_failed("Client ID must be the number shown on the Mendeley My Apps page, not your email.")
    if not re.fullmatch(r"[!-~]{1,256}", client_secret):
        return _mendeley_login_failed("Client Secret is empty or contains spaces. Copy it again from the My Apps page.")
    with _mendeley_login_lock:
        running = _mendeley_login.get("proc")
        if running is None or running.poll() is not None:
            _mendeley_login.clear()
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
                    probe.bind(("", MENDELEY_LOGIN_PORT))
            except OSError:
                return _mendeley_login_failed(
                    f"Port {MENDELEY_LOGIN_PORT} is in use. Close any other Mendeley login window, wait a minute, then try again."
                )
            try:
                proc = subprocess.Popen(
                    [str(find_mendeley_auth() or install_mendeley_mcp(quiet=True)[1]), "login"],
                    env={**os.environ, "MENDELEY_CLIENT_ID": client_id, "MENDELEY_CLIENT_SECRET": client_secret},
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except (OSError, RuntimeError) as exc:
                return _mendeley_login_failed(f"Could not start the Mendeley login: {redact_secrets(str(exc))}")
            lines: list[str] = []
            reader = threading.Thread(target=lambda: lines.extend(iter(proc.stdout.readline, "")), daemon=True)
            reader.start()
            timer = threading.Timer(MENDELEY_LOGIN_TIMEOUT_SECONDS, proc.terminate)
            timer.daemon = True
            timer.start()
            _mendeley_login.update(proc=proc, lines=lines, reader=reader, timer=timer)
            atexit.unregister(cancel_mendeley_login)
            atexit.register(cancel_mendeley_login)
    return mendeley_login_status()


def _mendeley_login_failed(message: str) -> dict[str, Any]:
    return {"ok": False, "status": "failed", "message": message, "error": message}


def mendeley_login_status() -> dict[str, Any]:
    """Report the background login as idle, waiting, success, or failed. Raw helper output is never returned."""
    login = dict(_mendeley_login)
    proc = login.get("proc")
    if proc is None:
        return {"ok": True, "status": "idle", "message": ""}
    code = proc.poll()
    if code is None:
        url = re.search(r"https://api\.mendeley\.com/oauth/authorize\?\S+", "".join(list(login["lines"])))
        return {
            "ok": True,
            "status": "waiting",
            "message": "Approve access in the browser page that opened.",
            "auth_url": url.group(0) if url else "",
        }
    login["timer"].cancel()
    login["reader"].join(timeout=2)
    if code == 0:
        return {"ok": True, "status": "success", "message": "Mendeley login saved."}
    output = "".join(list(login["lines"])).lower()
    if "token exchange failed" in output:
        return _mendeley_login_failed("Mendeley rejected the Client ID or Client Secret. Check both on the My Apps page, then try again.")
    if "authentication failed" in output:
        return _mendeley_login_failed("Access was not approved in the browser. Try again and approve the request.")
    return _mendeley_login_failed("The login stopped before it finished. Try again.")


def cancel_mendeley_login() -> dict[str, Any]:
    """Stop a login that is still waiting for the browser. Saved credentials stay untouched."""
    with _mendeley_login_lock:
        proc = _mendeley_login.get("proc")
        if proc is not None:
            _mendeley_login["timer"].cancel()
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=10)
        _mendeley_login.clear()
    return mendeley_login_status()


def run_mendeley_login_action(action: Any, client_id: Any = "", client_secret: Any = "") -> dict[str, Any]:
    """Dispatch the wizard's Mendeley login action (shared by the GUI and the MCP App)."""
    if action == "install":
        try:
            if find_mendeley_auth() is None:
                install_mendeley_mcp(quiet=True)
        except (OSError, RuntimeError) as exc:
            return _mendeley_login_failed(f"Could not install mendeley-mcp: {redact_secrets(str(exc))}")
        return {"ok": True, "status": "installed", "message": "mendeley-mcp installed."}
    if action == "start" and isinstance(client_id, str) and isinstance(client_secret, str):
        return start_mendeley_login(client_id, client_secret)
    if action == "status":
        return mendeley_login_status()
    if action == "cancel":
        return cancel_mendeley_login()
    return _mendeley_login_failed("Parameter 'action' must be install, start, status, or cancel.")


def check_mendeley_auth_status() -> bool:
    """Report whether a mendeley-auth login is saved, without network, keyring access, or exposing any value."""
    try:
        data = json.loads((Path.home() / ".config" / "mendeley-mcp" / "credentials.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(data, dict) and bool(data.get("client_id"))


def check_openalex_bridge_auth_status() -> bool:
    """Report whether OpenAlex bridge OAuth tokens are saved, without network or exposing any value."""
    override = os.environ.get("SITAKA_OPENALEX_OAUTH_PATH", "").strip()
    token_path = Path(override).expanduser() if override else (Path.home() / ".sitaka" / "openalex_oauth.json")
    try:
        data = json.loads(token_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(data, dict) and bool(
        str(data.get("access_token") or "").strip() or str(data.get("refresh_token") or "").strip()
    )


def antigravity_openalex_transport() -> Optional[str]:
    """Return Antigravity's registered openalex-mcp transport: 'bridge', 'direct', or None."""
    cfg_path = _json_host_path("antigravity")
    if cfg_path is None:
        return None
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    servers = data.get("mcpServers")
    if not isinstance(servers, dict):
        return None
    entry = servers.get("openalex-mcp")
    if not isinstance(entry, dict):
        return None
    if "serverUrl" in entry or "url" in entry:
        return "direct"
    args = entry.get("args")
    if isinstance(entry.get("command"), str) and isinstance(args, list) and any(
        isinstance(a, str) and "openalex-bridge" in a for a in args
    ):
        return "bridge"
    return "direct"


def _active_codex_mcps() -> dict[str, str]:
    """Return active {server_name: command} entries from ~/.codex/config.toml (stdlib line match)."""
    cfg_path = Path.home() / ".codex" / "config.toml"
    if not cfg_path.is_file():
        return {}
    try:
        text = cfg_path.read_text(encoding="utf-8-sig")
    except (OSError, ValueError):
        return {}
    header_re = re.compile(r'(?m)^[ \t]*\[mcp_servers\.(?:"([^"]+)"|\'([^\']+)\'|([A-Za-z0-9_-]+))\][ \t]*(?:#.*)?$')
    any_header_re = re.compile(r"(?m)^[ \t]*\[")
    active: dict[str, str] = {}
    for m in header_re.finditer(text):
        name = m.group(1) or m.group(2) or m.group(3)
        nxt = any_header_re.search(text, m.end())
        body = text[m.end() : nxt.start() if nxt else len(text)]
        if re.search(r"(?m)^[ \t]*enabled[ \t]*=[ \t]*false\b", body):
            continue
        cmd_m = re.search(r'(?m)^[ \t]*command[ \t]*=[ \t]*(?:"([^"]*)"|\'([^\']*)\')', body)
        cmd = (cmd_m.group(1) if cmd_m.group(1) is not None else cmd_m.group(2)) if cmd_m else ""
        active[name] = cmd
    return active


def _active_hermes_mcps() -> dict[str, str]:
    """Return active {server_name: command} entries from Hermes config.yaml (stdlib block match)."""
    # Windows builds of Hermes also keep a config under AppData/Local.
    paths = (Path.home() / ".hermes" / "config.yaml", Path.home() / "AppData" / "Local" / "hermes" / "config.yaml")
    active: dict[str, str] = {}
    for cfg_path in paths:
        if not cfg_path.is_file():
            continue
        try:
            raw = cfg_path.read_text(encoding="utf-8-sig")
        except (OSError, ValueError):
            continue
        block_m = re.search(r"(?m)^mcp_servers:[ \t]*\r?\n((?:[ \t#].*(?:\r?\n|$)|\r?\n)*)", raw)
        if not block_m:
            continue
        block = block_m.group(1)
        indents = [
            len(line) - len(line.lstrip(" "))
            for line in block.splitlines()
            if line.strip() and not line.lstrip().startswith("#") and line.startswith(" ")
        ]
        if not indents:
            continue
        entry_re = re.compile(rf'(?m)^{" " * min(indents)}(?:"([^"]+)"|\'([^\']+)\'|([A-Za-z0-9_-]+))[ \t]*:(.*)$')
        matches = list(entry_re.finditer(block))
        for idx, m in enumerate(matches):
            name = m.group(1) or m.group(2) or m.group(3)
            end = matches[idx + 1].start() if idx + 1 < len(matches) else len(block)
            body = block[m.end() : end]
            if re.search(r"(?m)^[ \t]+(?:enabled[ \t]*:[ \t]*false|disabled[ \t]*:[ \t]*true)\b", body, re.IGNORECASE):
                continue
            cmd_m = re.search(r"(?m)^[ \t]+command[ \t]*:[ \t]*(.*)$", body)
            cmd = cmd_m.group(1).strip().strip("\"'") if cmd_m else ""
            active[name] = cmd
    return active


def find_mendeley_duplicates(hosts: list[str]) -> dict[str, dict[str, Any]]:
    """Map hosts that already run Mendeley under another name to {name, both}; both = mendeley-mcp runs there too."""
    found: dict[str, dict[str, Any]] = {}
    for host in hosts:
        cfg_path = _json_host_path(host)
        if cfg_path is not None:
            if not cfg_path.is_file():
                continue
            try:
                data = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
            except (OSError, ValueError):
                continue
            servers = data.get(_host_specific_servers(host, {}, "")[1]) if isinstance(data, dict) else None
            if not isinstance(servers, dict):
                continue
            active = {
                name: str(entry.get("command", ""))
                for name, entry in servers.items()
                if isinstance(entry, dict) and entry.get("disabled") is not True and entry.get("enabled") is not False
            }
        elif host == "codex":
            active = _active_codex_mcps()
        elif host == "hermes":
            active = _active_hermes_mcps()
        else:
            continue
        for name, command in active.items():
            if name != "mendeley-mcp" and (name == "mendeley" or "mendeley-mcp" in command):
                found[host] = {"name": name, "both": "mendeley-mcp" in active}
                break
    return found


def mendeley_skip_message(host: str, name: str) -> str:
    return (
        f"{host}: skipped mendeley-mcp because the MCP entry '{name}' already runs Mendeley there. "
        f"To switch to mendeley-mcp, remove '{name}' first."
    )


def _resolve_sitaka_python(repo_root: Optional[Path] = None) -> str:
    """Prefer the repository .venv Python for sitaka-mcp when available, else sys.executable."""
    root = repo_root or REPO_ROOT
    venv_python = (
        root / ".venv" / "Scripts" / "python.exe"
        if os.name == "nt"
        else root / ".venv" / "bin" / "python"
    )
    if venv_python.is_file():
        return os.path.abspath(str(venv_python))
    return sys.executable


def _load_mcp_template_entry(mcp_id: str, mcp_dir: Optional[Path] = None) -> Optional[dict]:
    """Load canonical server entry from mcp/<template>.json, returning None if unavailable."""
    filename = MCP_TEMPLATE_FILES.get(mcp_id)
    if not filename:
        return None
    template_path = (mcp_dir or (resolve_assets_root() / "mcp")) / filename
    if not template_path.is_file():
        return None
    try:
        data = json.loads(template_path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    servers = data.get("mcpServers")
    if not isinstance(servers, dict):
        return None
    entry = servers.get(mcp_id)
    if not isinstance(entry, dict):
        return None
    return json.loads(json.dumps(entry))


def _substitute_placeholders(value: object, replacements: dict[str, str]) -> object:
    if isinstance(value, str):
        rendered = value
        for token, repl in replacements.items():
            rendered = rendered.replace(token, repl)
        return rendered
    if isinstance(value, list):
        return [_substitute_placeholders(item, replacements) for item in value]
    if isinstance(value, dict):
        return {k: _substitute_placeholders(v, replacements) for k, v in value.items()}
    return value


def _redact_preview_value(value: object, secrets: list[str]) -> object:
    if isinstance(value, str):
        redacted = value
        for secret in secrets:
            cleaned = secret.strip()
            if cleaned and cleaned in redacted:
                redacted = redacted.replace(cleaned, mask_secret(cleaned))
        return redacted
    if isinstance(value, list):
        return [_redact_preview_value(item, secrets) for item in value]
    if isinstance(value, dict):
        return {k: _redact_preview_value(v, secrets) for k, v in value.items()}
    return value


def _build_mcp_payloads(
    selected_mcps: list[str],
    env_map: dict[str, str],
    pubmed_paths: Optional[tuple[Path, Path]],
    arxiv_storage: Path,
    *,
    mcp_dir: Optional[Path] = None,
    repo_root: Optional[Path] = None,
    mendeley_command: Optional[Path] = None,
) -> dict[str, dict]:
    """Build host-agnostic MCP server specs rendered from mcp/*.json templates with safe fallbacks."""
    servers: dict[str, dict] = {}
    for mid in selected_mcps:
        tpl = _load_mcp_template_entry(mid, mcp_dir=mcp_dir)

        if mid == "pubmed-mcp" and pubmed_paths is not None:
            py_path, srv_path = pubmed_paths
            entry = tpl or {
                "command": "${SITAKA_PUBMED_MCP_PYTHON}",
                "args": ["${SITAKA_PUBMED_MCP_SERVER}"],
                "env": {
                    "NCBI_API_KEY": "${NCBI_API_KEY}",
                    "NCBI_EMAIL": "${NCBI_EMAIL}",
                },
            }
            rendered = _substitute_placeholders(
                entry,
                {
                    "${SITAKA_PUBMED_MCP_PYTHON}": str(py_path),
                    "${SITAKA_PUBMED_MCP_SERVER}": str(srv_path),
                },
            )
            assert isinstance(rendered, dict)
            env_dict = {}
            for k in ("NCBI_API_KEY", "NCBI_EMAIL"):
                if env_map.get(k):
                    env_dict[k] = env_map[k]
            if env_dict:
                rendered["env"] = env_dict
            else:
                rendered.pop("env", None)
            servers["pubmed-mcp"] = rendered
        elif mid == "arxiv-mcp-server":
            entry = tpl or {
                "command": "uvx",
                "args": ["arxiv-mcp-server==0.8.2", "--storage-path", "${SITAKA_ARXIV_STORAGE_PATH}"],
            }
            rendered = _substitute_placeholders(entry, {"${SITAKA_ARXIV_STORAGE_PATH}": str(arxiv_storage)})
            assert isinstance(rendered, dict)
            servers["arxiv-mcp-server"] = rendered
        elif mid == "paper-search-mcp":
            entry = tpl or {
                "command": "uvx",
                "args": ["--with", "mcp<2", "paper-search-mcp==0.1.4"],
                "env": {
                    "SEMANTIC_SCHOLAR_API_KEY": "${SEMANTIC_SCHOLAR_API_KEY}",
                    "CORE_API_KEY": "${CORE_API_KEY}",
                    "IEEE_API_KEY": "${IEEE_API_KEY}",
                },
            }
            env_dict = {}
            for k in ("SEMANTIC_SCHOLAR_API_KEY", "CORE_API_KEY", "IEEE_API_KEY"):
                if env_map.get(k):
                    env_dict[k] = env_map[k]
            if env_dict:
                entry["env"] = env_dict
            else:
                entry.pop("env", None)
            servers["paper-search-mcp"] = entry
        elif mid == "serpapi-mcp":
            key = env_map.get("SERPAPI_API_KEY", "").strip()
            url_key = key if is_valid_env_value(key) else "${SERPAPI_API_KEY}"
            entry = tpl or {
                "serverUrl": "https://mcp.serpapi.com/mcp",
                "headers": {"Authorization": "Bearer ${SERPAPI_API_KEY}"},
            }
            rendered = _substitute_placeholders(entry, {"${SERPAPI_API_KEY}": url_key})
            assert isinstance(rendered, dict)
            servers["serpapi-mcp"] = rendered
        elif mid == "openalex-mcp":
            servers["openalex-mcp"] = tpl or {"serverUrl": "https://mcp.openalex.org/mcp"}
        elif mid == "hal-mcp":
            servers["hal-mcp"] = tpl or {"serverUrl": "https://api.archives-ouvertes.fr/mcp"}
        elif mid == "scix-mcp":
            ads_key = env_map.get("NASA_ADS_API_KEY", "").strip()
            scix_token = ads_key if is_valid_env_value(ads_key) else "${NASA_ADS_API_KEY}"
            entry = tpl or {
                "command": "npx",
                "args": ["-y", "scix-mcp@1.1.0"],
                "env": {"SCIX_API_TOKEN": "${NASA_ADS_API_KEY}"},
            }
            rendered = _substitute_placeholders(entry, {"${NASA_ADS_API_KEY}": scix_token})
            assert isinstance(rendered, dict)
            servers["scix-mcp"] = rendered
        elif mid == "sitaka-mcp":
            entry = tpl or {}
            entry["command"] = _resolve_sitaka_python(repo_root=repo_root)
            entry["args"] = ["-m", "sitaka_research.cli", "mcp"]
            servers["sitaka-mcp"] = entry
        elif mid == "shamela-mcp":
            servers["shamela-mcp"] = tpl or {"serverUrl": "https://mcp.shamela.ws"}
        elif mid == "mendeley-mcp":
            entry = tpl or {"command": "mendeley-mcp", "args": []}
            if mendeley_command is not None:
                entry["command"] = str(mendeley_command)
            servers["mendeley-mcp"] = entry
    return servers


def _parse_mcp_selection(
    raw_tokens: list[str],
    on_unknown: Optional[Callable[[str], None]] = None,
) -> list[str]:
    """Resolve MCP server names, numbers (1-11), or 'all' into canonical MCP IDs."""
    mcp_map = {
        "1": "pubmed-mcp",
        "2": "arxiv-mcp-server",
        "3": "paper-search-mcp",
        "4": "serpapi-mcp",
        "5": "openalex-mcp",
        "6": "hal-mcp",
        "7": "scix-mcp",
        "8": "sitaka-mcp",
        "9": "shamela-mcp",
        "10": "mendeley-mcp",
    }
    mcp_aliases = {"shamela": "shamela-mcp", "mendeley": "mendeley-mcp"}
    valid_ids = set(mcp_map.values())
    selected: list[str] = []
    for item in raw_tokens:
        for tok in item.replace(",", " ").split():
            cleaned = tok.strip().lower()
            if not cleaned or cleaned == "0":
                continue
            if cleaned in ("11", "all"):
                for mid in mcp_map.values():
                    if mid not in selected:
                        selected.append(mid)
            elif cleaned in mcp_map:
                mid = mcp_map[cleaned]
                if mid not in selected:
                    selected.append(mid)
            elif cleaned in mcp_aliases:
                mid = mcp_aliases[cleaned]
                if mid not in selected:
                    selected.append(mid)
            elif cleaned in valid_ids:
                if cleaned not in selected:
                    selected.append(cleaned)
            elif on_unknown is not None:
                on_unknown(tok)
    return selected


def _parse_platforms(raw_platforms: Optional[list[str]]) -> list[str]:
    if not raw_platforms:
        return []
    aliases = {
        "claude-code": "claude",
        "gemini-cli": "gemini",
        "github-copilot": "copilot",
    }
    parsed: list[str] = []
    for item in raw_platforms:
        for tok in item.replace(",", " ").split():
            cleaned = aliases.get(tok.strip().lower(), tok.strip().lower())
            if cleaned in VALID_HOSTS and cleaned not in parsed:
                parsed.append(cleaned)
    return parsed


def _extract_mcp_env_map(lines: list[str]) -> dict[str, str]:
    return {
        k: (val if is_valid_env_value(val := get_line_env_value(lines, k)) else "")
        for k in (
            "NCBI_API_KEY",
            "NCBI_EMAIL",
            "SEMANTIC_SCHOLAR_API_KEY",
            "CORE_API_KEY",
            "IEEE_API_KEY",
            "SERPAPI_API_KEY",
            "NASA_ADS_API_KEY",
        )
    }


def _host_specific_servers(
    host: str,
    servers: dict[str, dict],
    serpapi_key: str,
    *,
    repo_root: Optional[Path] = None,
) -> tuple[dict[str, dict], str]:
    """Adapt host-agnostic payloads to a specific JSON host schema and root key."""
    if host == "antigravity":
        out: dict[str, dict] = {}
        for name, cfg in servers.items():
            if name == "openalex-mcp" and "serverUrl" in cfg:
                # Workaround for ourresearch/openalex-mcp-server#3: Antigravity's Go MCP SDK
                # aborts when GET /mcp returns 200 OK with an immediately-closed empty SSE stream.
                out[name] = {
                    "command": _resolve_sitaka_python(repo_root=repo_root),
                    "args": ["-m", "sitaka_research.cli", "openalex-bridge"],
                }
            else:
                out[name] = cfg
        return out, "mcpServers"
    if host == "claude":
        out: dict[str, dict] = {}
        for name, cfg in servers.items():
            if name == "serpapi-mcp":
                out[name] = {
                    "type": "http",
                    "url": "https://mcp.serpapi.com/mcp",
                    "headers": {"Authorization": f"Bearer {serpapi_key or '${SERPAPI_API_KEY}'}"},
                }
            elif "serverUrl" in cfg:
                out[name] = {"type": "http", "url": cfg["serverUrl"]}
            else:
                out[name] = cfg
        return out, "mcpServers"
    if host == "cursor":
        out = {}
        for name, cfg in servers.items():
            if name == "serpapi-mcp":
                out[name] = {
                    "url": "https://mcp.serpapi.com/mcp",
                    "headers": {"Authorization": f"Bearer {serpapi_key or '${SERPAPI_API_KEY}'}"},
                }
            elif "serverUrl" in cfg:
                out[name] = {"url": cfg["serverUrl"]}
            else:
                out[name] = cfg
        return out, "mcpServers"
    if host == "windsurf":
        out = {}
        for name, cfg in servers.items():
            if name == "serpapi-mcp":
                out[name] = {
                    "serverUrl": "https://mcp.serpapi.com/mcp",
                    "headers": {"Authorization": f"Bearer {serpapi_key or '${SERPAPI_API_KEY}'}"},
                }
            elif "serverUrl" in cfg:
                out[name] = {"serverUrl": cfg["serverUrl"]}
            else:
                out[name] = cfg
        return out, "mcpServers"
    if host == "gemini":
        out = {}
        for name, cfg in servers.items():
            if name == "serpapi-mcp":
                out[name] = {
                    "httpUrl": "https://mcp.serpapi.com/mcp",
                    "headers": {"Authorization": f"Bearer {serpapi_key or '${SERPAPI_API_KEY}'}"},
                }
            elif "serverUrl" in cfg:
                out[name] = {"httpUrl": cfg["serverUrl"]}
            else:
                out[name] = cfg
        return out, "mcpServers"
    if host == "opencode":
        out = {}
        for name, cfg in servers.items():
            if name == "serpapi-mcp":
                out[name] = {
                    "type": "remote",
                    "url": "https://mcp.serpapi.com/mcp",
                    "headers": {"Authorization": f"Bearer {serpapi_key or '{env:SERPAPI_API_KEY}'}"},
                    "enabled": True,
                }
            elif "serverUrl" in cfg:
                out[name] = {"type": "remote", "url": cfg["serverUrl"], "enabled": True}
            else:
                entry: dict[str, Any] = {
                    "type": "local",
                    "command": [cfg["command"], *(cfg.get("args") or [])],
                    "enabled": True,
                }
                if cfg.get("env"):
                    entry["environment"] = dict(cfg["env"])
                out[name] = entry
        return out, "mcp"
    if host == "copilot":
        out = {}
        for name, cfg in servers.items():
            if name == "serpapi-mcp":
                out[name] = {
                    "type": "http",
                    "url": "https://mcp.serpapi.com/mcp",
                    "headers": {"Authorization": f"Bearer {serpapi_key or '${SERPAPI_API_KEY}'}"},
                }
            elif "serverUrl" in cfg:
                out[name] = {"type": "http", "url": cfg["serverUrl"]}
            else:
                entry = {
                    "type": "stdio",
                    "command": cfg["command"],
                    "args": list(cfg.get("args") or []),
                }
                if cfg.get("env"):
                    entry["env"] = dict(cfg["env"])
                out[name] = entry
        return out, "mcpServers"
    return servers, "mcpServers"


def _json_host_path(host: str) -> Optional[Path]:
    home = Path.home()
    mapping = {
        "antigravity": home / ".gemini" / "config" / "mcp_config.json",
        "claude": home / ".claude.json",
        "cursor": home / ".cursor" / "mcp.json",
        "windsurf": home / ".codeium" / "windsurf" / "mcp_config.json",
        "gemini": home / ".gemini" / "settings.json",
        "opencode": home / ".config" / "opencode" / "opencode.json",
        "copilot": home / ".copilot" / "mcp-config.json",
    }
    return mapping.get(host)


def installed_mcps(host: str) -> list[str]:
    """Return the catalog MCP IDs registered in one host's config (read-only; unreadable configs count as empty)."""
    json_path = _json_host_path(host)
    try:
        if json_path is not None:
            data = json.loads(json_path.read_text(encoding="utf-8-sig"))
            servers = data.get(_host_specific_servers(host, {}, "")[1]) if isinstance(data, dict) else None
            return [m for m in MCP_TEMPLATE_FILES if isinstance(servers, dict) and m in servers]
        # shortcut: line match instead of a TOML/YAML parser, upgrade if a host allows inline tables here
        if host == "codex":
            text = (Path.home() / ".codex" / "config.toml").read_text(encoding="utf-8-sig")
            return [m for m in MCP_TEMPLATE_FILES if re.search(rf'(?m)^\s*\[mcp_servers\.(["\']?){re.escape(m)}\1\]', text)]
        if host == "hermes":
            # Windows builds of Hermes also keep a config under AppData/Local.
            paths = (Path.home() / ".hermes" / "config.yaml", Path.home() / "AppData" / "Local" / "hermes" / "config.yaml")
            blocks = [
                re.search(r"(?m)^mcp_servers:[ \t]*\r?\n((?:[ \t#].*(?:\r?\n|$)|\r?\n)*)", p.read_text(encoding="utf-8-sig"))
                for p in paths
                if p.is_file()
            ]
            text = "\n".join(b.group(1) for b in blocks if b)
            return [m for m in MCP_TEMPLATE_FILES if re.search(rf'(?m)^\s+(["\']?){re.escape(m)}\1:', text)]
    except (OSError, ValueError):
        pass
    return []


# What each MCP needs before it works: helper tool, required .env key, or a separate login.
MCP_REQUIREMENTS: dict[str, dict[str, str]] = {
    "pubmed-mcp": {"tool": "git", "note": "NCBI key is optional (faster requests)."},
    "arxiv-mcp-server": {"tool": "uvx"},
    "paper-search-mcp": {"tool": "uvx", "note": "Semantic Scholar, CORE, and IEEE keys are optional."},
    "serpapi-mcp": {"key": "SERPAPI_API_KEY"},
    "openalex-mcp": {"login": "Needs a one-time OpenAlex sign-in."},
    "scix-mcp": {"tool": "npx", "key": "NASA_ADS_API_KEY"},
    "mendeley-mcp": {"login": "Needs a one-time login."},
}


def mcp_readiness(
    mcp_id: str,
    env_map: dict[str, str],
    *,
    installed_hosts: Optional[list[str]] = None,
    antigravity_transport: Optional[str] = None,
) -> dict[str, Any]:
    """Classify one MCP as ready, needs_tool, needs_key, or needs_login. Never returns key values."""
    req = MCP_REQUIREMENTS.get(mcp_id, {})
    missing: list[dict[str, str]] = []
    if "tool" in req and shutil.which(req["tool"]) is None:
        missing.append({"kind": "tool", "name": req["tool"]})
    if "key" in req and not is_valid_env_value(env_map.get(req["key"])):
        missing.append({"kind": "key", "name": req["key"]})
    if "login" in req:
        if mcp_id == "mendeley-mcp":
            if not check_mendeley_auth_status():
                missing.append({"kind": "login", "name": req["login"]})
        elif mcp_id == "openalex-mcp":
            hosts = list(installed_hosts or [])
            ag_transport = antigravity_transport if antigravity_transport is not None else antigravity_openalex_transport()
            antigravity_only_bridge = (
                hosts == ["antigravity"]
                and ag_transport == "bridge"
                and check_openalex_bridge_auth_status()
            )
            if not antigravity_only_bridge:
                if "antigravity" in hosts and ag_transport == "direct":
                    missing.append(
                        {
                            "kind": "login",
                            "name": "Antigravity uses legacy direct OpenAlex URL; re-apply setup to switch to the local bridge.",
                        }
                    )
                else:
                    missing.append({"kind": "login", "name": req["login"]})
        else:
            missing.append({"kind": "login", "name": req["login"]})
    return {
        "status": f"needs_{missing[0]['kind']}" if missing else "ready",
        "missing": missing,
        "note": req.get("note", ""),
    }


MCP_VENV_IDS: tuple[str, ...] = ("pubmed-mcp", "mendeley-mcp")


def _mcp_install_dir(mcp_id: str) -> Path:
    return Path.home() / ".sitaka" / "mcp-servers" / mcp_id


def _remove_install_dir(mcp_id: str) -> None:
    """Delete one isolated install. The rename first fails cleanly while the server still runs, so nothing is half-deleted."""
    target = _mcp_install_dir(mcp_id)
    if target.resolve() != target.parent.resolve() / mcp_id:
        raise ValueError(f"{target} is a link; remove it manually.")
    trash = target.with_name(f".{mcp_id}.removing-{os.getpid()}")
    os.replace(target, trash)

    def _retry_writable(func: Callable[..., Any], path: str, _exc: Any) -> None:
        os.chmod(path, stat.S_IWRITE)  # git marks its object files read-only on Windows
        func(path)

    shutil.rmtree(trash, onerror=_retry_writable)


def preview_or_apply_uninstall_mcp(
    selected_mcps: list[str],
    hosts: list[str],
    *,
    dry_run: bool,
    remove_venv: bool = False,
) -> dict[str, Any]:
    """Preview or apply MCP removal. Removes config entries only, plus isolated venvs on request; never credentials."""
    mcps = _parse_mcp_selection(selected_mcps)
    canonical_hosts = _parse_platforms(hosts)
    if not mcps or not (canonical_hosts or remove_venv):
        return {"ok": False, "error": "Select at least one MCP server and one AI host to uninstall from."}

    warnings: list[str] = []
    results: list[dict[str, Any]] = []
    for host in canonical_hosts:
        cfg_path = _json_host_path(host)
        if cfg_path is None:
            present = installed_mcps(host)
            commands = [f"{host} mcp remove {m}" for m in mcps if m in present]
            results.append(
                {
                    "host": host,
                    "status": "manual_cli" if commands else "not_found",
                    "path": HOST_CONFIG_TARGETS[host],
                    "removed": [],
                    "commands": commands,
                    "message": "Run the command(s) in your terminal; Sitaka does not edit this config."
                    if commands
                    else "None of the selected MCP servers are registered here.",
                }
            )
            continue
        row: dict[str, Any] = {"host": host, "path": str(cfg_path), "removed": [], "commands": [], "backup_path": None}
        try:
            root_key = _host_specific_servers(host, {}, "")[1]
            removed, backup = remove_mcp_entries(cfg_path, mcps, root_key, dry_run=dry_run)
            row["backup_path"] = str(backup) if backup else None
            row["removed"] = removed
            row["status"] = ("would_remove" if dry_run else "removed") if removed else "not_found"
            row["message"] = (
                f"{'Would remove' if dry_run else 'Removed'} {', '.join(removed)}."
                if removed
                else "None of the selected MCP servers are registered here."
            )
            if host == "claude" and removed and dry_run:
                warnings.append("Quit Claude Code first; a running session can write the old entry back.")
        except (ValueError, OSError) as exc:
            row["status"] = "error"
            row["message"] = redact_secrets(str(exc))
        results.append(row)

    venvs: list[dict[str, str]] = []
    if remove_venv:
        for mcp_id in (m for m in MCP_VENV_IDS if m in mcps and _mcp_install_dir(m).is_dir()):
            venv_row = {"mcp": mcp_id, "path": str(_mcp_install_dir(mcp_id)), "status": "would_remove", "message": ""}
            going_away = {h for h in canonical_hosts if dry_run and _json_host_path(h)}
            still_used = [h for h in VALID_HOSTS if h not in going_away and mcp_id in installed_mcps(h)]
            if still_used:
                venv_row["status"] = "skipped"
                venv_row["message"] = f"Kept: still registered in {', '.join(still_used)}. Remove it there first."
            elif not dry_run:
                try:
                    _remove_install_dir(mcp_id)
                    venv_row["status"] = "removed"
                except (ValueError, OSError) as exc:
                    venv_row["status"] = "error"
                    venv_row["message"] = f"Close your AI app, then try again. {redact_secrets(str(exc))}"
            venvs.append(venv_row)

    mendeley_logout = ""
    if "mendeley-mcp" in mcps and check_mendeley_auth_status():
        if find_mendeley_auth():
            mendeley_logout = mendeley_login_command().removesuffix("login") + "logout"
            how = "run the logout command yourself" + (" before removing the isolated environment" if remove_venv else "")
        else:
            how = (
                "delete ~/.config/mendeley-mcp/credentials.json and the 'mendeley-mcp' entries "
                "in your system credential manager yourself"
            )
        warnings.append(f"Your Mendeley login is kept. To delete it too, {how}.")

    failed = [f"{r['host']}: {r['message']}" for r in results if r["status"] == "error"]
    failed += [f"{v['mcp']}: {v['message']}" for v in venvs if v["status"] == "error"]
    return {
        "ok": not failed,
        "dry_run": dry_run,
        "mcps": mcps,
        "results": results,
        "venvs": venvs,
        "mendeley_logout_command": mendeley_logout,
        "warnings": warnings,
        **({"error": "; ".join(failed)} if failed else {}),
    }


def _skill_platform_paths() -> dict[str, Path]:
    home = Path.home()
    return {
        "antigravity": home / ".gemini" / "config" / "skills" / "sitaka-academic-research-suite",
        "hermes": home / ".hermes" / "skills" / "sitaka-academic-research-suite",
        "claude": home / ".claude" / "skills" / "sitaka-academic-research-suite",
        "codex": home / ".codex" / "skills" / "sitaka-academic-research-suite",
        "shared": home / ".agents" / "skills" / "sitaka-academic-research-suite",
        "cursor": home / ".cursor" / "skills" / "sitaka-academic-research-suite",
        "windsurf": home / ".codeium" / "windsurf" / "skills" / "sitaka-academic-research-suite",
        "gemini": home / ".gemini" / "skills" / "sitaka-academic-research-suite",
        "opencode": home / ".config" / "opencode" / "skills" / "sitaka-academic-research-suite",
        "copilot": home / ".copilot" / "skills" / "sitaka-academic-research-suite",
    }


def detect_installed_hosts() -> list[str]:
    """Auto-detect installed AI agent hosts on disk or PATH."""
    home = Path.home()
    checks: tuple[tuple[str, bool], ...] = (
        ("antigravity", (home / ".gemini" / "config").exists() or (home / ".gemini" / "antigravity").exists()),
        ("hermes", (home / ".hermes").exists() or shutil.which("hermes") is not None),
        (
            "claude",
            (home / ".claude").exists() or (home / ".claude.json").exists() or shutil.which("claude") is not None,
        ),
        ("codex", (home / ".codex").exists() or shutil.which("codex") is not None),
        ("cursor", (home / ".cursor").exists() or shutil.which("cursor") is not None),
        ("windsurf", (home / ".codeium" / "windsurf").exists() or shutil.which("windsurf") is not None),
        (
            "gemini",
            (home / ".gemini" / "settings.json").exists()
            or (home / ".gemini" / "skills").exists()
            or shutil.which("gemini") is not None,
        ),
        ("opencode", (home / ".config" / "opencode").exists() or shutil.which("opencode") is not None),
        ("copilot", (home / ".copilot").exists() or shutil.which("copilot") is not None),
    )
    return [host for host, present in checks if present]


def get_skills_install_status() -> dict[str, bool]:
    """Return mapping of skill platform ID -> True when Sitaka SKILL.md is installed there."""
    return {host: (dest / "SKILL.md").is_file() for host, dest in _skill_platform_paths().items()}


def install_skills_for_hosts(
    hosts: list[str],
    *,
    dry_run: bool = False,
    repo_root: Optional[Path] = None,
) -> dict[str, Any]:
    """Stage-and-swap install Sitaka SKILL.md, GSD suite, and 12 top-level command skills."""
    src_root = resolve_assets_root(repo_root)
    manifest_src = src_root / "SKILL.md"
    platform_paths = _skill_platform_paths()

    normalized: list[str] = []
    aliases = {"claude-code": "claude", "gemini-cli": "gemini", "github-copilot": "copilot"}
    for raw in hosts:
        cleaned = aliases.get(raw.strip().lower(), raw.strip().lower())
        if cleaned in platform_paths and cleaned not in normalized:
            normalized.append(cleaned)

    if not normalized:
        return {"ok": False, "error": "Select at least one target platform for skill installation.", "results": []}

    if not manifest_src.is_file():
        return {
            "ok": False,
            "error": f"Sitaka skill source assets (SKILL.md) not found at {src_root}.",
            "results": [],
        }

    available_top_skills = [
        name for name in TOP_LEVEL_SKILLS if (src_root / "skills" / name / "SKILL.md").is_file()
    ]

    if dry_run:
        preview_items = [
            {
                "host": host,
                "dest": str(platform_paths[host]),
                "skills_root": str(platform_paths[host].parent),
                "top_level_skills": len(available_top_skills),
                "status": "would_install",
            }
            for host in normalized
        ]
        return {
            "ok": True,
            "dry_run": True,
            "top_level_skills": len(available_top_skills),
            "preview": preview_items,
            "warnings": [],
        }

    results: list[dict[str, Any]] = []
    pid = os.getpid()
    for host in normalized:
        dest = platform_paths[host]
        stage_dir = dest / f".sitaka-stage-{pid}"
        try:
            dest.mkdir(parents=True, exist_ok=True)
            if stage_dir.exists():
                shutil.rmtree(stage_dir)
            stage_dir.mkdir(parents=True, exist_ok=True)

            shutil.copy2(manifest_src, stage_dir / "SKILL.md")
            for sub in SKILL_ASSET_DIRS:
                src_sub = src_root / sub
                if src_sub.is_dir():
                    shutil.copytree(src_sub, stage_dir / sub)

            os.replace(stage_dir / "SKILL.md", dest / "SKILL.md")
            for sub in SKILL_ASSET_DIRS:
                staged_sub = stage_dir / sub
                dst_sub = dest / sub
                if staged_sub.exists():
                    if dst_sub.exists():
                        shutil.rmtree(dst_sub)
                    shutil.move(str(staged_sub), str(dst_sub))
            for legacy_sub in LEGACY_SKILL_ASSET_DIRS:
                dst_legacy = dest / legacy_sub
                if dst_legacy.exists():
                    shutil.rmtree(dst_legacy)

            skills_root = dest.parent
            synced_count = 0
            for cmd_skill in available_top_skills:
                src_cmd = src_root / "skills" / cmd_skill
                dst_cmd = skills_root / cmd_skill
                cmd_stage = skills_root / f".sitaka-cmd-stage-{cmd_skill}-{pid}"
                if cmd_stage.exists():
                    shutil.rmtree(cmd_stage)
                try:
                    shutil.copytree(src_cmd, cmd_stage)
                    if dst_cmd.exists():
                        shutil.rmtree(dst_cmd)
                    shutil.move(str(cmd_stage), str(dst_cmd))
                    synced_count += 1
                finally:
                    if cmd_stage.exists():
                        shutil.rmtree(cmd_stage, ignore_errors=True)

            results.append(
                {
                    "host": host,
                    "status": "installed",
                    "dest": str(dest),
                    "skills_root": str(skills_root),
                    "top_level_skills": synced_count,
                    "message": f"Installed Sitaka suite + {synced_count} command skills to {skills_root}",
                }
            )
        except OSError as exc:
            results.append({"host": host, "status": "error", "dest": str(dest), "message": redact_secrets(str(exc))})
        finally:
            if stage_dir.exists():
                shutil.rmtree(stage_dir, ignore_errors=True)

    return {
        "ok": all(r["status"] != "error" for r in results),
        "dry_run": False,
        "results": results,
        "warnings": [],
    }


def _resolve_desktop_dir() -> Path:
    """Resolve user Desktop directory (honoring Windows OneDrive folder redirection)."""
    if os.name == "nt":
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
            ) as key:
                raw_val, _ = winreg.QueryValueEx(key, "Desktop")
            if isinstance(raw_val, str) and raw_val.strip():
                expanded = os.path.expandvars(raw_val.strip())
                if expanded:
                    return Path(expanded)
        except (ImportError, OSError):
            pass
    return Path.home() / "Desktop"


def create_desktop_shortcut(
    repo_root: Optional[Path] = None,
    *,
    desktop_dir: Optional[Path] = None,
) -> dict[str, Any]:
    """Create an OS-native Desktop shortcut to reopen the standalone Sitaka Setup Wizard."""
    root = repo_root or REPO_ROOT
    desktop = desktop_dir or _resolve_desktop_dir()
    desktop.mkdir(parents=True, exist_ok=True)
    cli_exe = shutil.which("sitaka-research")

    if os.name == "nt":
        shortcut_path = desktop / "Sitaka Setup Wizard.cmd"
        if cli_exe:
            target = cli_exe
            arguments = "setup --gui"
            workdir = str(Path.home())
            start_flags = "/min "
        else:
            py_exe = Path(_resolve_sitaka_python(repo_root=root))
            pythonw = py_exe.with_name("pythonw.exe")
            use_pythonw = pythonw.is_file()
            target = str(pythonw if use_pythonw else py_exe)
            arguments = "-m sitaka_research.cli setup --gui"
            workdir = str(root if root.is_dir() else Path.home())
            start_flags = "" if use_pythonw else "/min "

        def _cmd_quote(value: str) -> str:
            if any(ch in value for ch in ("\r", "\n", "\x00")):
                raise ValueError("Shortcut path must not contain control characters.")
            cleaned = value.replace('"', "").replace("%", "%%")
            return f'"{cleaned}"'

        try:
            content = (
                "@echo off\n"
                "setlocal\n"
                f'start "" {start_flags}/d {_cmd_quote(workdir)} {_cmd_quote(target)} {arguments}\n'
            )
            shortcut_path.write_text(content, encoding="utf-8", newline="\r\n")
        except (OSError, ValueError) as exc:
            return {"ok": False, "error": f"Failed to create Desktop shortcut: {exc}"}
        return {
            "ok": True,
            "path": str(shortcut_path),
            "message": f"Created Desktop shortcut: {shortcut_path}",
        }

    if sys.platform == "darwin":
        shortcut_path = desktop / "Sitaka Setup Wizard.command"
        if cli_exe:
            content = f"#!/usr/bin/env bash\nexec {shlex.quote(cli_exe)} setup --gui\n"
        else:
            py = _resolve_sitaka_python(repo_root=root)
            content = f"#!/usr/bin/env bash\nexec {shlex.quote(py)} -m sitaka_research.cli setup --gui\n"
        shortcut_path.write_text(content, encoding="utf-8", newline="\n")
        os.chmod(shortcut_path, 0o755)
        return {"ok": True, "path": str(shortcut_path), "message": f"Created Desktop shortcut: {shortcut_path}"}

    def _escape_desktop_exec_arg(arg: str) -> str:
        escaped = (
            arg.replace("\\", "\\\\")
            .replace('"', '\\"')
            .replace("$", "\\$")
            .replace("`", "\\`")
            .replace("%", "%%")
        )
        return f'"{escaped}"'

    shortcut_path = desktop / "sitaka-setup-wizard.desktop"
    if cli_exe:
        exec_line = f"{_escape_desktop_exec_arg(cli_exe)} setup --gui"
    else:
        py = _resolve_sitaka_python(repo_root=root)
        exec_line = f"{_escape_desktop_exec_arg(py)} -m sitaka_research.cli setup --gui"
    desktop_entry = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=Sitaka Setup Wizard\n"
        "Comment=Configure Sitaka scholarly databases, skills, and MCP servers\n"
        f"Exec={exec_line}\n"
        "Terminal=false\n"
        "Categories=Education;Science;Utility;\n"
    )
    shortcut_path.write_text(desktop_entry, encoding="utf-8", newline="\n")
    os.chmod(shortcut_path, 0o755)
    return {"ok": True, "path": str(shortcut_path), "message": f"Created Desktop shortcut: {shortcut_path}"}


def get_wizard_state(env_path: Optional[Path] = None) -> dict[str, Any]:
    """Return full masked setup wizard state (never exposes raw secret values)."""
    target_env = env_path or default_env_path()
    lines = target_env.read_text(encoding="utf-8").splitlines() if target_env.is_file() else []
    if target_env.is_file():
        load_env(target_env, override=True)

    rows = list_provider_statuses()
    groups = summarize_provider_categories()
    ready_count = sum(1 for r in rows if r["status"] == "READY")

    shared_emails = {var: get_line_env_value(lines, var) for var in SHARED_EMAIL_VARS}
    valid_email = next((v for v in shared_emails.values() if _is_valid_email(v)), "")

    masked_vars: dict[str, dict[str, Any]] = {}
    for var in sorted(ALLOWED_ENV_KEYS):
        raw = get_line_env_value(lines, var)
        is_set = _is_valid_email(raw) if var.endswith("_EMAIL") else is_valid_env_value(raw)
        is_plain_var = (
            var in BRANCH_MODE_OPTIONS
            or var in ("NASA_ADS_BASE_URL", "SUPP_AI_DATA_DIR", "WOS_DATABASE_ID")
            or var.endswith("_EMAIL")
        )
        if is_plain_var:
            display = raw if is_set else ""
        else:
            display = mask_secret(raw) if is_set else ""

        env_configured = False
        env_display = ""
        if not is_set:
            env_val = get_env(var) or ""
            env_valid = _is_valid_email(env_val) if var.endswith("_EMAIL") else is_valid_env_value(env_val)
            if env_valid:
                env_configured = True
                env_display = env_val.strip() if is_plain_var else mask_secret(env_val)

        masked_vars[var] = {
            "configured": is_set,
            "display": display,
            "env_configured": env_configured,
            "env_display": env_display,
            "signup_url": KEY_SIGNUP_URLS.get(var, ""),
            "hint": LOGIN_HINTS.get(var, ""),
        }

    oa_id = masked_vars["OPENAIRE_CLIENT_ID"]["configured"]
    oa_sec = masked_vars["OPENAIRE_CLIENT_SECRET"]["configured"]
    oa_ref = masked_vars["OPENAIRE_REFRESH_TOKEN"]["configured"]
    oa_acc = masked_vars["OPENAIRE_ACCESS_TOKEN"]["configured"]
    if oa_id and oa_sec:
        openaire_mode = "registered_basic"
    elif oa_ref:
        openaire_mode = "refresh_token"
    elif oa_acc:
        openaire_mode = "access_token"
    else:
        openaire_mode = "free"

    modes = {k: get_mode(k) for k in BRANCH_MODE_OPTIONS}
    modes["NASA_ADS_BASE_URL"] = get_line_env_value(lines, "NASA_ADS_BASE_URL") or "https://api.scixplorer.org/v1/search/query"
    modes["WOS_DATABASE_ID"] = get_line_env_value(lines, "WOS_DATABASE_ID") or (
        "WOK" if get_mode("WOS_API_MODE") == "expanded" else "WOS"
    )
    modes["OPENAIRE_MODE"] = openaire_mode

    prereqs = {
        "uv": shutil.which("uv") is not None,
        "uvx": shutil.which("uvx") is not None,
        "git": shutil.which("git") is not None,
        "npx": shutil.which("npx") is not None,
        "mendeley_mcp": mendeley_mcp_paths()[0].is_file(),
        "mendeley_auth": check_mendeley_auth_status(),
    }

    env_map = _extract_mcp_env_map(lines)
    mcps_by_host = {h: installed_mcps(h) for h in VALID_HOSTS}
    oa_ag_transport = antigravity_openalex_transport()
    oa_bridge_auth = check_openalex_bridge_auth_status()
    skills_status = get_skills_install_status()
    skills_installed_hosts = [h for h, installed in skills_status.items() if installed]
    mendeley_auth_found = find_mendeley_auth()
    mendeley_auth_target = mendeley_auth_found or mendeley_mcp_paths()[1]

    return {
        "env_path": str(target_env),
        "env_exists": target_env.is_file(),
        "ready_count": ready_count,
        "total_providers": len(rows),
        "breakdown": {
            "free_no_key": len(groups["free_no_key"]),
            "free_personal_key": len(groups["free_personal_key"]),
            "freemium_key": len(groups["freemium_key"]),
            "institutional_email_key": len(groups["institutional_email_key"]),
            "paid_only": len(groups["paid_only"]),
            "with_paid_branches": len(groups["with_paid_branches"]),
        },
        "providers": rows,
        "shared_email": valid_email,
        "shared_email_vars": list(SHARED_EMAIL_VARS),
        "modes": modes,
        "vars": masked_vars,
        "packages": {
            "free_key": list(PACKAGE_FREE_KEY_PROVIDERS),
            "freemium": list(PACKAGE_FREEMIUM_PROVIDERS),
            "institutional": list(PACKAGE_INSTITUTIONAL_PROVIDERS),
            "paid": list(PACKAGE_PAID_PROVIDERS),
            "optional_upgrades": [{"var": v, "provider_id": pid} for v, pid in OPTIONAL_UPGRADE_VARS],
        },
        "mcp_prereqs": prereqs,
        "mendeley_login_command": mendeley_login_command(),
        "mendeley_auth_path": str(mendeley_auth_target),
        "mendeley_auth_rel_home": _relative_to_home_posix(mendeley_auth_target),
        "mendeley_auth_tool": mendeley_auth_found is not None,
        "host_os": "windows" if os.name == "nt" else "posix",
        "mendeley_duplicates": find_mendeley_duplicates(list(VALID_HOSTS)),
        "global_cli_available": shutil.which("sitaka-research") is not None,
        "detected_hosts": detect_installed_hosts(),
        "current_version": __version__,
        "update": check_for_update(),
        "skills_source_available": (resolve_assets_root() / "SKILL.md").is_file(),
        "skills_installed_hosts": skills_installed_hosts,
        "shared_skills_target": str(_skill_platform_paths()["shared"]),
        "mcp_catalog": [
            {
                "id": mid,
                "template": fname,
                "description": MCP_DESCRIPTIONS.get(mid, ""),
                **mcp_readiness(
                    mid,
                    env_map,
                    installed_hosts=[h for h, ids in mcps_by_host.items() if mid in ids],
                    antigravity_transport=oa_ag_transport if mid == "openalex-mcp" else None,
                ),
                "installed_hosts": [h for h, ids in mcps_by_host.items() if mid in ids],
                "venv_installed": mid in MCP_VENV_IDS and _mcp_install_dir(mid).is_dir(),
                **(
                    {
                        "antigravity_transport": oa_ag_transport,
                        "bridge_authenticated": oa_bridge_auth,
                    }
                    if mid == "openalex-mcp"
                    else {}
                ),
            }
            for mid, fname in MCP_TEMPLATE_FILES.items()
        ],
        "host_catalog": [
            {"id": hid, "target": target}
            for hid, target in HOST_CONFIG_TARGETS.items()
        ],
    }


def save_shared_email(email: str, env_path: Optional[Path] = None) -> dict[str, Any]:
    """Validate and apply one email to CROSSREF_EMAIL, UNPAYWALL_EMAIL, and NCBI_EMAIL."""
    cleaned = email.strip()
    if not _is_valid_email(cleaned):
        return {"ok": False, "error": "Invalid email address or placeholder value."}
    target_env = env_path or default_env_path()
    lines = sync_env_template(target_env)
    for var in SHARED_EMAIL_VARS:
        lines = set_env_var(lines, var, cleaned)
    save_env_lines(target_env, lines)
    load_env(target_env, override=True)
    return {
        "ok": True,
        "message": f"Applied '{cleaned}' to {', '.join(SHARED_EMAIL_VARS)}.",
        "state": get_wizard_state(target_env),
    }


def test_wizard_key(
    var: str,
    value: str = "",
    *,
    secondary_value: str = "",
    use_saved: bool = False,
    env_path: Optional[Path] = None,
    key_tester: Optional[Callable[[str, str], tuple[PingStatus, str]]] = None,
    openaire_tester: Optional[Callable[[str, str], tuple[PingStatus, str]]] = None,
) -> dict[str, Any]:
    """Run a 3-state live credential test (supporting saved values and OpenAIRE Basic pairing)."""
    cleaned_var = var.strip()
    cleaned_val = value.strip()
    cleaned_secondary = secondary_value.strip()
    if not cleaned_var:
        return {"ok": False, "error": "Parameter 'var' must be a non-empty string."}

    if use_saved and not cleaned_val:
        cleaned_val = get_saved_env_value(cleaned_var, env_path=env_path)
        if not cleaned_val:
            return {"ok": False, "error": f"No saved value configured for {cleaned_var}."}

    if not cleaned_val:
        return {
            "ok": False,
            "error": "Parameters 'var' and 'value' (or 'use_saved=true') must be provided.",
        }

    test_key_fn = key_tester or live_test_key
    test_openaire_fn = openaire_tester or live_test_openaire_client_credentials

    if cleaned_var == "OPENAIRE_CLIENT_ID":
        secret = cleaned_secondary or get_saved_env_value("OPENAIRE_CLIENT_SECRET", env_path=env_path)
        if secret:
            status, message = test_openaire_fn(cleaned_val, secret)
        else:
            status, message = (
                "unverified",
                "Save or enter OPENAIRE_CLIENT_SECRET to test OpenAIRE Basic credentials.",
            )
    elif cleaned_var == "OPENAIRE_CLIENT_SECRET":
        client_id = cleaned_secondary or get_saved_env_value("OPENAIRE_CLIENT_ID", env_path=env_path)
        if client_id:
            status, message = test_openaire_fn(client_id, cleaned_val)
        else:
            status, message = (
                "unverified",
                "Save or enter OPENAIRE_CLIENT_ID to test OpenAIRE Basic credentials.",
            )
    else:
        status, message = test_key_fn(cleaned_var, cleaned_val)

    return {"ok": True, "status": status, "message": message}


def save_env_updates(updates: dict[str, str], env_path: Optional[Path] = None) -> dict[str, Any]:
    """Validate and atomically persist one or more allowed .env variables."""
    if not updates:
        return {"ok": False, "error": "No updates provided."}
    unknown = [k for k in updates if k not in ALLOWED_ENV_KEYS]
    if unknown:
        return {"ok": False, "error": f"Unsupported environment variable(s): {', '.join(sorted(unknown))}."}

    normalized_updates: dict[str, str] = {}
    for k, raw_val in updates.items():
        val = str(raw_val).strip()
        if k in BRANCH_MODE_OPTIONS:
            allowed_vals, _ = BRANCH_MODE_OPTIONS[k]
            if val.lower() not in allowed_vals:
                return {"ok": False, "error": f"Invalid value {val!r} for {k}. Allowed: {list(allowed_vals)}."}
            val = val.lower()
        elif k == "NASA_ADS_BASE_URL":
            if val:
                try:
                    resolve_nasa_ads_base_url(val)
                except ValueError as exc:
                    return {"ok": False, "error": str(exc)}
        elif k == "WOS_DATABASE_ID":
            try:
                val = validate_wos_database_id(val)
            except ValueError as exc:
                return {"ok": False, "error": str(exc)}
        elif k.endswith("_EMAIL") and val and not _is_valid_email(val):
            return {"ok": False, "error": f"Invalid email format for {k}."}
        elif val and k != "SUPP_AI_DATA_DIR" and not is_valid_env_value(val):
            return {"ok": False, "error": f"Value for {k} looks like a placeholder."}
        normalized_updates[k] = val

    target_env = env_path or default_env_path()
    lines = sync_env_template(target_env)
    saved_keys: list[str] = []
    for k, val in normalized_updates.items():
        lines = set_env_var(lines, k, val)
        saved_keys.append(k)
    save_env_lines(target_env, lines)
    load_env(target_env, override=True)
    return {
        "ok": True,
        "saved_keys": saved_keys,
        "message": f"Saved {len(saved_keys)} setting(s): {', '.join(saved_keys)}.",
        "state": get_wizard_state(target_env),
    }


def preview_or_apply_stage4_mcp(
    selected_mcps: list[str],
    hosts: list[str],
    *,
    dry_run: bool,
    env_path: Optional[Path] = None,
    install_skills: bool = False,
    include_shared_skills: bool = False,
    repo_root: Optional[Path] = None,
) -> dict[str, Any]:
    """Structured Stage 4 preview (dry-run) or atomic apply for MCP servers and optional Skills/GSD."""
    canonical_mcps = _parse_mcp_selection(selected_mcps)
    canonical_hosts = _parse_platforms(hosts)
    if not canonical_hosts and not (install_skills and include_shared_skills):
        return {"ok": False, "error": "Select at least one target AI host."}
    if not canonical_mcps and not install_skills:
        return {"ok": False, "error": "Select at least one MCP server or enable Skills installation."}

    skill_hosts: list[str] = list(canonical_hosts)
    if install_skills and include_shared_skills and "shared" not in skill_hosts:
        skill_hosts.append("shared")

    skills_payload: Optional[dict[str, Any]] = None
    warnings: list[str] = []
    if install_skills and skill_hosts:
        skills_payload = install_skills_for_hosts(skill_hosts, dry_run=dry_run, repo_root=repo_root)
        if not skills_payload.get("ok") and skills_payload.get("error"):
            warnings.append(str(skills_payload["error"]))

    if not canonical_mcps:
        if dry_run:
            return {
                "ok": bool(skills_payload and skills_payload.get("ok")),
                "dry_run": True,
                "mcps": [],
                "hosts": [{"host": h, "target": HOST_CONFIG_TARGETS.get(h, h)} for h in canonical_hosts],
                "preview": {},
                "skills_preview": (skills_payload or {}).get("preview", []),
                "warnings": warnings,
                **({"error": skills_payload["error"]} if skills_payload and not skills_payload.get("ok") else {}),
            }
        return {
            "ok": bool(skills_payload and skills_payload.get("ok")),
            "dry_run": False,
            "mcps": [],
            "results": [],
            "skills_results": (skills_payload or {}).get("results", []),
            "warnings": warnings,
            **({"error": skills_payload["error"]} if skills_payload and not skills_payload.get("ok") else {}),
        }

    target_env = env_path or default_env_path()
    lines = target_env.read_text(encoding="utf-8").splitlines() if target_env.is_file() else []
    env_map = _extract_mcp_env_map(lines)
    serpapi_key = env_map.get("SERPAPI_API_KEY", "") if is_valid_env_value(env_map.get("SERPAPI_API_KEY")) else ""

    pubmed_paths: Optional[tuple[Path, Path]] = None
    if "pubmed-mcp" in canonical_mcps:
        install_dir = Path.home() / ".sitaka" / "mcp-servers" / "pubmed-mcp"
        venv_py = (
            install_dir / ".venv" / "Scripts" / "python.exe"
            if os.name == "nt"
            else install_dir / ".venv" / "bin" / "python"
        )
        if dry_run:
            pubmed_paths = (venv_py, install_dir / "server.py")
        elif shutil.which("git") is None:
            warnings.append("Skipped pubmed-mcp because 'git' is not installed.")
            canonical_mcps = [m for m in canonical_mcps if m != "pubmed-mcp"]
        else:
            try:
                pubmed_paths = install_pubmed_mcp(quiet=True)
            except Exception as exc:  # noqa: BLE001
                warnings.append(f"Failed to install pubmed-mcp: {redact_secrets(str(exc))}")
                canonical_mcps = [m for m in canonical_mcps if m != "pubmed-mcp"]

    mendeley_command: Optional[Path] = None
    mendeley_dups = find_mendeley_duplicates(canonical_hosts) if "mendeley-mcp" in canonical_mcps else {}
    warnings.extend(mendeley_skip_message(host, dup["name"]) for host, dup in mendeley_dups.items())
    only_duplicates = bool(mendeley_dups) and len(mendeley_dups) == len(canonical_hosts)
    if only_duplicates:
        canonical_mcps = [m for m in canonical_mcps if m != "mendeley-mcp"]
    if "mendeley-mcp" in canonical_mcps:
        mendeley_command = mendeley_mcp_paths()[0]
        if not dry_run:
            try:
                mendeley_command = install_mendeley_mcp(quiet=True)[0]
            except Exception as exc:  # noqa: BLE001
                warnings.append(f"Failed to install mendeley-mcp: {redact_secrets(str(exc))}")
                canonical_mcps = [m for m in canonical_mcps if m != "mendeley-mcp"]

    arxiv_storage = (Path.home() / ".sitaka" / "arxiv_papers").resolve()
    if "arxiv-mcp-server" in canonical_mcps and not dry_run:
        arxiv_storage.mkdir(parents=True, exist_ok=True)

    servers = _build_mcp_payloads(
        canonical_mcps, env_map, pubmed_paths, arxiv_storage, repo_root=repo_root, mendeley_command=mendeley_command
    )
    if not servers and not only_duplicates:
        return {"ok": False, "error": "No MCP servers ready to configure.", "warnings": warnings}

    def servers_for(host: str) -> dict[str, Any]:
        return {k: v for k, v in servers.items() if k != "mendeley-mcp" or host not in mendeley_dups}

    secret_values = [v for k, v in env_map.items() if not k.endswith("_EMAIL") and is_valid_env_value(v)]
    redacted_preview = _redact_preview_value(servers, secret_values)

    if dry_run:
        host_previews: dict[str, Any] = {}
        for host in canonical_hosts:
            if _json_host_path(host) is not None:
                host_servers, root_key = _host_specific_servers(
                    host, servers_for(host), serpapi_key, repo_root=repo_root
                )
                host_previews[host] = _redact_preview_value({root_key: host_servers}, secret_values)
            else:
                host_previews[host] = {
                    "mode": "manual_cli",
                    "command": f"sitaka-research setup --stage 4 --mcp {' '.join(servers.keys())} --platforms {host}",
                    "servers": redacted_preview,
                }
        out_preview: dict[str, Any] = {
            "ok": True if (skills_payload is None or skills_payload.get("ok")) else False,
            "dry_run": True,
            "mcps": list(servers.keys()),
            "hosts": [{"host": h, "target": HOST_CONFIG_TARGETS.get(h, h)} for h in canonical_hosts],
            "preview": host_previews,
            "warnings": warnings,
        }
        if skills_payload is not None:
            out_preview["skills_preview"] = skills_payload.get("preview", [])
        return out_preview

    results: list[dict[str, Any]] = []
    for host in canonical_hosts:
        cfg_path = _json_host_path(host)
        if not servers_for(host):
            results.append({"host": host, "status": "skipped", "message": "Nothing to add. Mendeley is already set up here."})
        elif cfg_path is not None:
            try:
                host_servers, root_key = _host_specific_servers(
                    host, servers_for(host), serpapi_key, repo_root=repo_root
                )
                out_path, bak_path = safe_merge_mcp_config(cfg_path, host_servers, root_key=root_key)
                results.append(
                    {
                        "host": host,
                        "status": "merged",
                        "path": str(out_path),
                        "backup_path": str(bak_path) if bak_path else None,
                        "message": f"Merged {len(host_servers)} server(s) into {out_path}",
                    }
                )
            except (json.JSONDecodeError, ValueError, OSError) as exc:
                results.append({"host": host, "status": "error", "message": redact_secrets(str(exc))})
        else:
            results.append(
                {
                    "host": host,
                    "status": "manual_cli",
                    "target": HOST_CONFIG_TARGETS.get(host, host),
                    "message": f"Run 'sitaka-research setup --stage 4 --mcp {' '.join(servers.keys())} --platforms {host}' in a terminal for {host} CLI/TOML/YAML registration.",
                }
            )

    skills_ok = True if skills_payload is None else bool(skills_payload.get("ok"))
    out_apply: dict[str, Any] = {
        "ok": all(r["status"] != "error" for r in results) and skills_ok,
        "dry_run": False,
        "mcps": list(servers.keys()),
        "results": results,
        "warnings": warnings,
    }
    if skills_payload is not None:
        out_apply["skills_results"] = skills_payload.get("results", [])
    return out_apply
