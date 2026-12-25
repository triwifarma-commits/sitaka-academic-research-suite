"""Environment loader and static catalog of all 25 academic providers."""

from __future__ import annotations

import ipaddress
import os
import re
import urllib.parse
from collections.abc import Mapping, Sequence
from pathlib import Path
from types import MappingProxyType
from typing import Optional

from .models import ProviderSpec

REPO_ROOT = Path(__file__).resolve().parents[2]

_ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_EXPORT_PREFIX_RE = re.compile(r"^export\s+(.+)$")
_UNQUOTE_DOUBLE_RE = re.compile(r'\\(["\\])')
_INLINE_COMMENT_RE = re.compile(r"\s+#")


def _parse_dotenv_line(raw: str) -> Optional[tuple[str, str]]:
    """Parse a single .env line handling BOM, inline comments, symmetric quotes, and empty strings."""
    line = raw.lstrip("\ufeff").strip()
    if not line or line.startswith("#") or "=" not in line:
        return None
    k, v = line.split("=", 1)
    k = k.strip()
    if match := _EXPORT_PREFIX_RE.match(k):
        k = match.group(1).strip()
    if not k or not _ENV_KEY_RE.match(k):
        return None

    v = v.strip()
    if not v:
        return k, ""

    if v[0] in ('"', "'"):
        quote = v[0]
        end_idx = -1
        i = 1
        while i < len(v):
            if quote == '"' and v[i] == "\\" and i + 1 < len(v):
                i += 2
                continue
            if v[i] == quote:
                end_idx = i
                break
            i += 1
        if end_idx != -1:
            remainder = v[end_idx + 1 :].strip()
            if not remainder or remainder.startswith("#"):
                inner = v[1:end_idx]
                if quote == '"':
                    inner = _UNQUOTE_DOUBLE_RE.sub(r"\1", inner)
                return k, inner

    if v.startswith("#"):
        return k, ""
    v = _INLINE_COMMENT_RE.split(v, maxsplit=1)[0]
    return k, v.strip()


parse_dotenv_line = _parse_dotenv_line


def _fallback_read_dotenv(dotenv_path: Path) -> dict[str, str]:
    """Zero-dependency .env parser returning a key-value mapping."""
    values: dict[str, str] = {}
    if not Path(dotenv_path).is_file():
        return values
    for raw in Path(dotenv_path).read_text(encoding="utf-8-sig").splitlines():
        parsed = _parse_dotenv_line(raw)
        if not parsed:
            continue
        k, v = parsed
        values[k] = v
    return values


def _fallback_load_dotenv(dotenv_path: Optional[Path] = None, override: bool = False) -> bool:
    """Zero-dependency .env loader supporting UTF-8 BOM, inline comments, symmetric quotes, and empty values."""
    if not dotenv_path or not Path(dotenv_path).is_file():
        return False
    for k, v in _fallback_read_dotenv(Path(dotenv_path)).items():
        if override or k not in os.environ:
            os.environ[k] = v
    return True


try:
    from dotenv import dotenv_values, load_dotenv
except ImportError:  # pragma: no cover - zero-dependency fallback
    dotenv_values = None
    load_dotenv = _fallback_load_dotenv


def _read_dotenv_file(dotenv_path: Path) -> dict[str, str]:
    """Read a .env file into a dict using python-dotenv when available, else zero-dep fallback."""
    if dotenv_values is not None:
        parsed = dotenv_values(dotenv_path=dotenv_path, encoding="utf-8-sig")
        return {k: v for k, v in parsed.items() if k and v is not None}
    return _fallback_read_dotenv(dotenv_path)


PLACEHOLDER_MARKERS = (
    "your_",
    "your-",
    "replace_me",
    "changeme",
    "example.com",
    "example.org",
    "example.net",
)
_PLACEHOLDER_EXACT = frozenset({"todo", "tbd", "placeholder"})
_XXX_PLACEHOLDER_RE = re.compile(r"^x{3,}$")

BRANCH_MODE_OPTIONS: Mapping[str, tuple[tuple[str, ...], str]] = MappingProxyType(
    {
        "SITAKA_TIER_MODE": (("free", "balanced", "full"), "balanced"),
        "CROSSREF_MODE": (("auto", "polite", "plus"), "auto"),
        "SEMANTIC_SCHOLAR_MODE": (("auto", "public", "key"), "auto"),
        "SPRINGER_API_MODE": (("meta", "openaccess"), "meta"),
        "CORE_API_ENDPOINT": (("works", "outputs"), "works"),
        "WOS_API_MODE": (("expanded", "starter"), "expanded"),
    }
)


OS_ENV_ONLY_VARS: frozenset[str] = frozenset(
    {
        "SITAKA_SETUP_APP_HTML",
        "SITAKA_ALLOW_CUSTOM_ENDPOINTS",
        "SITAKA_UPDATE_CACHE_PATH",
    }
)
UNTRUSTED_CWD_BLOCKED_ENV_VARS: frozenset[str] = frozenset(
    {
        *OS_ENV_ONLY_VARS,
        "NASA_ADS_BASE_URL",
        "SHAMELA_MCP_URL",
        "SUPP_AI_DATA_DIR",
    }
)
ALLOWED_NASA_ADS_HOSTS: frozenset[str] = frozenset(
    {
        "api.scixplorer.org",
        "api.adsabs.harvard.edu",
    }
)
ALLOWED_SHAMELA_HOSTS: frozenset[str] = frozenset({"mcp.shamela.ws"})
_TRUTHY_ENV_VALUES = frozenset({"1", "true", "yes", "on"})


def _resolve_path_safe(path: Path) -> Path:
    try:
        return path.resolve()
    except OSError:
        return path


def is_untrusted_cwd_env(path: Path, *, explicit_env: Optional[Path] = None) -> bool:
    """Return True when `path` is a project-local CWD .env outside trusted Sitaka locations."""
    resolved = _resolve_path_safe(path)
    cwd_env = _resolve_path_safe(Path.cwd() / ".env")
    if resolved != cwd_env:
        return False

    trusted = {
        _resolve_path_safe(Path.home() / ".config" / "sitaka-research" / ".env"),
        _resolve_path_safe(REPO_ROOT / ".env"),
    }
    if explicit_env is not None:
        trusted.add(_resolve_path_safe(Path(explicit_env)))
    return resolved not in trusted


def filter_dotenv_values(
    path: Path,
    values: Mapping[str, str],
    *,
    explicit_env: Optional[Path] = None,
) -> dict[str, str]:
    """Strip disallowed override variables from parsed .env mappings based on file trust."""
    blocked = (
        UNTRUSTED_CWD_BLOCKED_ENV_VARS
        if is_untrusted_cwd_env(path, explicit_env=explicit_env)
        else OS_ENV_ONLY_VARS
    )
    return {k: v for k, v in values.items() if k not in blocked}


def load_env(env_path: Optional[Path] = None, override: bool = False) -> Optional[Path]:
    """Load .env from all existing candidates (explicit -> CWD -> ~/.config -> repo) without early-return."""
    raw_candidates: list[Path] = []
    if env_path:
        raw_candidates.append(Path(env_path))
    raw_candidates.append(Path.cwd() / ".env")
    raw_candidates.append(Path.home() / ".config" / "sitaka-research" / ".env")
    raw_candidates.append(REPO_ROOT / ".env")

    candidates: list[Path] = []
    seen: set[Path] = set()
    for p in raw_candidates:
        resolved = _resolve_path_safe(p)
        if resolved not in seen:
            seen.add(resolved)
            candidates.append(p)

    existing = [path for path in candidates if path.is_file()]
    if not existing:
        return None

    if override:
        for path in reversed(existing):
            filtered = filter_dotenv_values(path, _read_dotenv_file(path), explicit_env=env_path)
            for k, v in filtered.items():
                os.environ[k] = v
    else:
        merged: dict[str, str] = {}
        for path in existing:
            filtered = filter_dotenv_values(path, _read_dotenv_file(path), explicit_env=env_path)
            for k, v in filtered.items():
                if k not in merged or (not is_valid_env_value(merged[k]) and is_valid_env_value(v)):
                    merged[k] = v
        for k, v in merged.items():
            if k not in os.environ:
                os.environ[k] = v
    return existing[0]


def is_valid_env_value(value: Optional[str]) -> bool:
    """Return True if an env var is non-empty and not a placeholder."""
    if not value:
        return False
    lowered = value.strip().lower()
    if not lowered:
        return False
    if lowered in _PLACEHOLDER_EXACT:
        return False
    if lowered.startswith("<") and lowered.endswith(">") and len(lowered) >= 2:
        return False
    if _XXX_PLACEHOLDER_RE.match(lowered):
        return False
    return not any(marker in lowered for marker in PLACEHOLDER_MARKERS)


def get_env(name: str, default: str = "") -> str:
    val = os.getenv(name, "").strip()
    return val if is_valid_env_value(val) else default


def get_env_choice(
    name: str,
    allowed: Sequence[str],
    default: str,
    override: Optional[str] = None,
) -> str:
    """Return a normalized lowercase env value if in `allowed`, else `default`."""
    raw = (override if override is not None else get_env(name, default)).strip().lower()
    return raw if raw in allowed else default


def get_mode(name: str, override: Optional[str] = None) -> str:
    """Return the validated value for a declared tier or provider branch mode."""
    if name not in BRANCH_MODE_OPTIONS:
        raise KeyError(f"Unknown branch mode env var: {name}")
    allowed, default = BRANCH_MODE_OPTIONS[name]
    return get_env_choice(name, allowed, default, override=override)


def get_tier_mode(override: Optional[str] = None) -> str:
    """Return normalized global tier mode: 'free', 'balanced', or 'full'."""
    return get_mode("SITAKA_TIER_MODE", override=override)


def get_branch_modes() -> dict[str, str]:
    """Return validated values for all declared tier and provider branch modes."""
    return {name: get_mode(name) for name in BRANCH_MODE_OPTIONS}


PROVIDER_SPECS: tuple[ProviderSpec, ...] = (
    # --- Tier 1: Free / Polite / Public Pool (18 Providers) ---
    ProviderSpec(
        id="openalex",
        name="OpenAlex",
        tier="free",
        base_url="https://api.openalex.org/works",
        env_vars=("OPENALEX_API_KEY", "OPENALEX_EMAIL"),
        requires_key=False,
        recommends_email=False,
        access_model="free_no_key",
        paid_branches=("pay_as_you_go",),
        mcp_template="mcp/openalex-mcp.json",
        signup_url="https://openalex.org/settings/api-key",
        description="Open catalog of 300M+ scholarly works (CC0). Free anonymous ($0.10/day) or Free API key ($1/day, 10x budget); optional pay-as-you-go.",
    ),
    ProviderSpec(
        id="crossref",
        name="Crossref",
        tier="free",
        base_url="https://api.crossref.org/works",
        env_vars=("CROSSREF_EMAIL", "CROSSREF_PLUS_API_KEY"),
        requires_key=False,
        recommends_email=True,
        access_model="free_no_key",
        paid_branches=("metadata_plus",),
        mcp_template="mcp/paper-search-mcp.json",
        signup_url="https://www.crossref.org/documentation/retrieve-metadata/rest-api/access-and-authentication/",
        description="Authoritative DOI registry. Free Polite Pool via email; optional paid Metadata Plus key.",
    ),
    ProviderSpec(
        id="arxiv",
        name="arXiv",
        tier="free",
        base_url="https://export.arxiv.org/api/query",
        env_vars=(),
        requires_key=False,
        access_model="free_no_key",
        mcp_template="mcp/arxiv-mcp.json",
        signup_url="https://info.arxiv.org/help/api/",
        description="Open-access preprints in CS, Physics, Math, and Quantitative fields (no key; 3s rate limit).",
    ),
    ProviderSpec(
        id="unpaywall",
        name="Unpaywall",
        tier="free",
        base_url="https://api.unpaywall.org/v2",
        env_vars=("UNPAYWALL_EMAIL",),
        requires_key=False,
        recommends_email=True,
        access_model="free_no_key",
        signup_url="https://unpaywall.org/products/api",
        description="Phase-2 DOI->OA PDF enricher & direct DOI lookup (/v2/<doi>, email required, 100k/day; /v2/search retired 410).",
    ),
    ProviderSpec(
        id="europe_pmc",
        name="Europe PMC",
        tier="free",
        base_url="https://www.ebi.ac.uk/europepmc/webservices/rest/search",
        env_vars=(),
        requires_key=False,
        access_model="free_no_key",
        signup_url="https://europepmc.org/RestfulWebService",
        description="Biomedical and life sciences literature & OA full-text articles (no key, resultType=core).",
    ),
    ProviderSpec(
        id="doaj",
        name="DOAJ",
        tier="free",
        base_url="https://doaj.org/api/search/articles",
        env_vars=("DOAJ_API_KEY",),
        requires_key=False,
        access_model="free_no_key",
        signup_url="https://doaj.org/api/v4/docs",
        description="Directory of Open Access Journals peer-reviewed articles (CC0, free search; optional publisher CRUD key).",
    ),
    ProviderSpec(
        id="dblp",
        name="DBLP",
        tier="free",
        base_url="https://dblp.org/search/publ/api",
        env_vars=(),
        requires_key=False,
        access_model="free_no_key",
        signup_url="https://dblp.org/faq/How+to+use+the+dblp+search+API.html",
        description="CS bibliography (note: public endpoint may return HTTP 202 anti-bot gate).",
    ),
    ProviderSpec(
        id="openaire",
        name="OpenAIRE",
        tier="free",
        base_url="https://api.openaire.eu/graph/v2/researchProducts",
        env_vars=(
            "OPENAIRE_CLIENT_ID",
            "OPENAIRE_CLIENT_SECRET",
            "OPENAIRE_REFRESH_TOKEN",
            "OPENAIRE_ACCESS_TOKEN",
        ),
        requires_key=False,
        access_model="free_no_key",
        signup_url="https://develop.openaire.eu/personal-info",
        description="OpenAIRE Graph API v2 (CC-BY; 60 req/hr free, 7,200 req/hr with optional token/service credentials).",
    ),
    ProviderSpec(
        id="eric",
        name="ERIC",
        tier="free",
        base_url="https://api.ies.ed.gov/eric/",
        env_vars=(),
        requires_key=False,
        access_model="free_no_key",
        signup_url="https://eric.ed.gov/?api",
        description="Education Resources Information Center (free IES metadata & ERIC full-text PDFs).",
    ),
    ProviderSpec(
        id="hal",
        name="HAL Open Science",
        tier="free",
        base_url="https://api.archives-ouvertes.fr/search/",
        env_vars=(),
        requires_key=False,
        access_model="free_no_key",
        mcp_template="mcp/hal-mcp.json",
        signup_url="https://api.archives-ouvertes.fr/docs/search",
        description="French & international multidisciplinary open archive (Solr JSON + official CCSD MCP).",
    ),
    ProviderSpec(
        id="zenodo",
        name="Zenodo",
        tier="free",
        base_url="https://zenodo.org/api/records",
        env_vars=("ZENODO_ACCESS_TOKEN",),
        requires_key=False,
        access_model="free_no_key",
        signup_url="https://zenodo.org/account/settings/applications/tokens/new/",
        description="CERN open research repository (timeout 45s; 25/page & 60/min free, 100/page & 100/min with token).",
    ),
    ProviderSpec(
        id="biorxiv",
        name="bioRxiv / medRxiv",
        tier="free",
        base_url="https://api.biorxiv.org/details/biorxiv",
        env_vars=(),
        requires_key=False,
        access_model="free_no_key",
        mcp_template="mcp/paper-search-mcp.json",
        signup_url="https://api.biorxiv.org/",
        description="bioRxiv & medRxiv preprint servers (365-day window scan; full-archive search via Europe PMC / MCP).",
    ),
    ProviderSpec(
        id="pubmed",
        name="PubMed / NCBI",
        tier="free",
        base_url="https://eutils.ncbi.nlm.nih.gov/entrez/eutils",
        env_vars=("NCBI_API_KEY", "NCBI_EMAIL"),
        requires_key=False,
        recommends_email=True,
        access_model="free_no_key",
        mcp_template="mcp/pubmed-mcp.json",
        signup_url="https://account.ncbi.nlm.nih.gov/settings/",
        description="MEDLINE & biomedical literature (esearch + efetch XML + PMC OA PDF; 3 req/s free, 10 req/s with optional key).",
    ),
    ProviderSpec(
        id="semantic_scholar",
        name="Semantic Scholar",
        tier="free",
        base_url="https://api.semanticscholar.org/graph/v1/paper/search",
        env_vars=("SEMANTIC_SCHOLAR_API_KEY",),
        requires_key=False,
        access_model="free_no_key",
        requires_institutional_email=True,
        mcp_template="mcp/paper-search-mcp.json",
        signup_url="https://www.semanticscholar.org/product/api",
        description="Free public pool without key (429 retry); dedicated 1 RPS API key prioritizes institutional email.",
    ),
    # --- Tier 2: Free-Tier / Free-Key Providers (3 Providers: CORE, NASA ADS/SciX, Scopus Dev) ---
    ProviderSpec(
        id="core",
        name="CORE",
        tier="free_key",
        base_url="https://api.core.ac.uk/v3/search/works/",
        env_vars=("CORE_API_KEY",),
        requires_key=True,
        access_model="freemium_key",
        paid_branches=("supporting_institution", "vip"),
        mcp_template="mcp/paper-search-mcp.json",
        signup_url="https://core.ac.uk/services/api",
        description="Open-access aggregator (free key 1,000/day + full-text; paid institutional/VIP tiers).",
    ),
    ProviderSpec(
        id="nasa_ads",
        name="NASA ADS / SciX",
        tier="free_key",
        base_url="https://api.scixplorer.org/v1/search/query",
        env_vars=("NASA_ADS_API_KEY",),
        requires_key=True,
        access_model="free_personal_key",
        mcp_template="mcp/scix-mcp.json",
        signup_url="https://scixplorer.org/scixhelp/api-scix/",
        description="SciX / NASA ADS astrophysics, physics & general science portal (5,000 req/day free key + official MCP).",
    ),
    ProviderSpec(
        id="scopus",
        name="Scopus (Elsevier)",
        tier="free_key",
        base_url="https://api.elsevier.com/content/search/scopus",
        env_vars=("SCOPUS_API_KEY",),
        requires_key=True,
        access_model="freemium_key",
        paid_branches=("complete_view", "insttoken_fulltext"),
        signup_url="https://dev.elsevier.com/",
        description="Free dev key for STANDARD metadata search (20k/7d, max 25/req); COMPLETE view needs insttoken.",
    ),
    # --- Tier 3: Commercial / Institutional / Freemium API Key (4 Providers) ---
    ProviderSpec(
        id="springer_nature",
        name="Springer Nature",
        tier="commercial",
        base_url="https://api.springernature.com/meta/v2/json",
        env_vars=("SPRINGER_API_KEY",),
        requires_key=True,
        access_model="freemium_key",
        paid_branches=("premium_meta", "premium_openaccess", "tdm", "pharma", "lifescience_meta"),
        signup_url="https://dev.springernature.com/",
        description="Freemium Basic Plan (500/day, 100/min) for Meta v2 & Open Access API; Premium/TDM/Pharma/LifeScience need paid license.",
    ),
    ProviderSpec(
        id="ieee_xplore",
        name="IEEE Xplore",
        tier="commercial",
        base_url="https://ieeexploreapi.ieee.org/api/v1/search/articles",
        env_vars=("IEEE_API_KEY",),
        requires_key=True,
        access_model="institutional_email_key",
        requires_institutional_email=True,
        paid_branches=("chargeable_full_text",),
        mcp_template="mcp/paper-search-mcp.json",
        signup_url="https://developer.ieee.org/",
        description="Requires organization URL & manual review (8am-5pm ET Mon-Fri); Chargeable Full-Text needs sales setup.",
    ),
    ProviderSpec(
        id="google_scholar",
        name="Google Scholar (SerpAPI)",
        tier="commercial",
        base_url="https://serpapi.com/search.json",
        env_vars=("SERPAPI_API_KEY",),
        requires_key=True,
        access_model="freemium_key",
        paid_branches=("paid_plans",),
        mcp_template="mcp/serpapi-mcp.json",
        signup_url="https://serpapi.com/",
        description="Freemium Google Scholar via SerpAPI (250 free searches/month; paid plans above quota).",
    ),
    ProviderSpec(
        id="web_of_science",
        name="Web of Science (Clarivate)",
        tier="commercial",
        base_url="https://api.clarivate.com/api/wos",
        env_vars=("WOS_API_KEY",),
        requires_key=True,
        access_model="paid_only",
        paid_branches=("wos_expanded", "incites"),
        signup_url="https://developer.clarivate.com/apis/wos",
        description="Expanded & InCites require paid Clarivate license; WOS_API_MODE=starter supports WoS Starter Free Trial (50/day).",
    ),
    # --- Additional Free / No-Key Providers (#22-#25) ---
    ProviderSpec(
        id="datacite",
        name="DataCite",
        tier="free",
        base_url="https://api.datacite.org/dois",
        env_vars=(),
        requires_key=False,
        access_model="free_no_key",
        signup_url="https://support.datacite.org/docs/api",
        description="Open DOI registry for datasets, preprints, software & papers (500/5min free; 1,000/5min with User-Agent email).",
    ),
    ProviderSpec(
        id="plos",
        name="PLOS",
        tier="free",
        base_url="https://api.plos.org/search",
        env_vars=(),
        requires_key=False,
        access_model="free_no_key",
        signup_url="https://api.plos.org/",
        description="Open-access peer-reviewed PLOS journals via Solr API (free no-key; 7,200/day, 300/hr, 10/min, max 100 rows).",
    ),
    ProviderSpec(
        id="pmc",
        name="PubMed Central (PMC OA)",
        tier="free",
        base_url="https://eutils.ncbi.nlm.nih.gov/entrez/eutils",
        env_vars=("NCBI_API_KEY", "NCBI_EMAIL"),
        requires_key=False,
        access_model="free_no_key",
        mcp_template="mcp/pubmed-mcp.json",
        signup_url="https://pmc.ncbi.nlm.nih.gov/tools/developers/",
        description="Free full-text archive via NCBI PMC E-utilities efetch XML (3 req/s free; optional NCBI_API_KEY 10 req/s + pubmed-mcp).",
    ),
    ProviderSpec(
        id="opencitations",
        name="OpenCitations",
        tier="free",
        base_url="https://api.opencitations.net/index/v2/citation-count",
        env_vars=("OPENCITATIONS_ACCESS_TOKEN",),
        requires_key=False,
        access_model="free_no_key",
        signup_url="https://opencitations.net/accesstoken",
        description="Phase-2 DOI->citation enricher (Index v2) & direct DOI lookup (Meta v1); 180 req/min free, optional token.",
    ),
)

def _build_provider_index(specs: Sequence[ProviderSpec]) -> Mapping[str, ProviderSpec]:
    index: dict[str, ProviderSpec] = {}
    for spec in specs:
        if spec.id in index:
            raise ValueError(f"Duplicate ProviderSpec.id in catalog: {spec.id}")
        index[spec.id] = spec
    return MappingProxyType(index)


PROVIDER_SPECS_BY_ID: Mapping[str, ProviderSpec] = _build_provider_index(PROVIDER_SPECS)

NASA_ADS_ALIASES = {
    "scixplorer": "https://api.scixplorer.org/v1/search/query",
    "adsabs": "https://api.adsabs.harvard.edu/v1/search/query",
}
_WOS_DB_ID_RE = re.compile(r"^[A-Za-z0-9_-]{2,16}$")
_SENSITIVE_QUERY_KEYS = (
    "api_key",
    "apikey",
    "access_token",
    "token",
    "refreshToken",
    "key",
    "secret",
    "auth",
    "email",
    "mailto",
)
_SENSITIVE_QUERY_PARAM_RE = re.compile(
    "".join(
        (
            r"([?&](?:",
            "|".join(_SENSITIVE_QUERY_KEYS),
            r")=)",
            r"([^&\s'",
            r'\"\)\]]+)',
        )
    ),
    re.IGNORECASE,
)
_SERPAPI_PATH_KEY_RE = re.compile(
    "".join(
        (
            r"(https?://",
            r"mcp\.serpapi\.com/)",
            r"(?!\*\*\*/|",
            r"\$\{SERPAPI_API_KEY\}/)",
            r"([^/\s'",
            r'\"\)\]]+)',
            r"(/mcp\b)",
        )
    ),
    re.IGNORECASE,
)
_AUTH_HEADER_SECRET_RE = re.compile(
    "".join(
        (
            r"(Authorization\s*:\s*",
            r"(?:Bearer|Basic)\s+)",
            r"([^\s'",
            r'\"\)\],;]+)',
        )
    ),
    re.IGNORECASE,
)
_NON_SECRET_ENV_VARS = frozenset(
    {
        *BRANCH_MODE_OPTIONS.keys(),
        "NASA_ADS_BASE_URL",
        "WOS_DATABASE_ID",
        "SUPP_AI_DATA_DIR",
        "SHAMELA_MCP_URL",
        "SITAKA_SETUP_APP_HTML",
        "SITAKA_ALLOW_CUSTOM_ENDPOINTS",
        "SITAKA_UPDATE_CACHE_PATH",
    }
)
_EXTRA_SECRET_ENV_VARS = (
    "NCBI_EMAIL",
    "SCOPUS_INSTTOKEN",
    "CROSSREF_PLUS_API_KEY",
    "OPENAIRE_CLIENT_ID",
    "OPENAIRE_CLIENT_SECRET",
    "OPENAIRE_REFRESH_TOKEN",
    "OPENAIRE_ACCESS_TOKEN",
)


def _active_env_secrets() -> list[str]:
    """Return active non-placeholder secret values currently set in os.environ."""
    env_names: list[str] = []
    seen_names: set[str] = set()
    for spec in PROVIDER_SPECS:
        for name in spec.env_vars:
            if name not in seen_names:
                seen_names.add(name)
                env_names.append(name)
    for name in _EXTRA_SECRET_ENV_VARS:
        if name not in seen_names:
            seen_names.add(name)
            env_names.append(name)

    secrets: list[str] = []
    seen_vals: set[str] = set()
    for name in env_names:
        if name in _NON_SECRET_ENV_VARS:
            continue
        val = os.environ.get(name, "").strip()
        if is_valid_env_value(val) and val not in seen_vals:
            seen_vals.add(val)
            secrets.append(val)
    return secrets


def redact_secrets(text: str, *extra_secrets: str) -> str:
    """Redact API keys, tokens, auth headers, and sensitive query/path parameters from text."""
    if not text:
        return text

    sanitized = _SERPAPI_PATH_KEY_RE.sub(r"\1***\3", text)
    sanitized = _SENSITIVE_QUERY_PARAM_RE.sub(r"\1***", sanitized)
    sanitized = _AUTH_HEADER_SECRET_RE.sub(r"\1***", sanitized)

    candidates: set[str] = set()
    for raw_secret in (*extra_secrets, *_active_env_secrets()):
        if not raw_secret:
            continue
        cleaned = raw_secret.strip()
        if len(cleaned) < 4:
            continue
        candidates.add(cleaned)
        for encoded in (
            urllib.parse.quote(cleaned, safe=""),
            urllib.parse.quote(cleaned, safe="/"),
        ):
            if len(encoded) >= 4:
                candidates.add(encoded)

    for secret in sorted(candidates, key=len, reverse=True):
        sanitized = sanitized.replace(secret, "***")
    return sanitized


def _is_truthy_env(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in _TRUTHY_ENV_VALUES


def _is_local_or_private_host(hostname: str) -> bool:
    host = hostname.strip().rstrip(".").lower()
    if not host:
        return True
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        return True
    try:
        ip = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        return False
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


def _validate_https_endpoint_url(
    cleaned: str,
    *,
    label: str,
    allowed_hosts: frozenset[str],
    allow_custom: Optional[bool] = None,
) -> str:
    if any(ch.isspace() for ch in cleaned):
        raise ValueError(f"{label} must not contain whitespace.")

    parsed = urllib.parse.urlparse(cleaned)
    if parsed.scheme.lower() != "https":
        raise ValueError(f"{label} must use https:// scheme (got {parsed.scheme!r}).")
    if not parsed.hostname:
        raise ValueError(f"{label} must include a valid hostname.")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError(f"{label} must not contain embedded userinfo credentials.")

    host = parsed.hostname.strip().rstrip(".").lower()
    if _is_local_or_private_host(host):
        raise ValueError(f"{label} host {parsed.hostname!r} is a forbidden local/private address.")

    custom_enabled = (
        _is_truthy_env("SITAKA_ALLOW_CUSTOM_ENDPOINTS") if allow_custom is None else bool(allow_custom)
    )
    if host not in allowed_hosts and not custom_enabled:
        allowed_str = ", ".join(sorted(allowed_hosts))
        raise ValueError(
            f"{label} host {parsed.hostname!r} is not in allowlist ({allowed_str}). "
            "Set SITAKA_ALLOW_CUSTOM_ENDPOINTS=1 in the OS environment to allow custom public HTTPS mirrors."
        )

    return cleaned


def resolve_nasa_ads_base_url(
    raw: Optional[str],
    *,
    default: str = "https://api.scixplorer.org/v1/search/query",
    allow_custom: Optional[bool] = None,
) -> str:
    """Resolve and validate a NASA ADS / SciX base URL or alias."""
    cleaned = (raw or "").strip()
    if not cleaned:
        return default

    alias_key = cleaned.lower()
    if alias_key in NASA_ADS_ALIASES:
        return NASA_ADS_ALIASES[alias_key]

    return _validate_https_endpoint_url(
        cleaned,
        label="NASA ADS base URL",
        allowed_hosts=ALLOWED_NASA_ADS_HOSTS,
        allow_custom=allow_custom,
    )


def resolve_shamela_mcp_url(
    raw: Optional[str],
    *,
    default: str = "https://mcp.shamela.ws",
    allow_custom: Optional[bool] = None,
) -> str:
    """Resolve and validate a Shamela Remote MCP URL."""
    cleaned = (raw or "").strip()
    if not cleaned:
        return default

    return _validate_https_endpoint_url(
        cleaned,
        label="Shamela MCP URL",
        allowed_hosts=ALLOWED_SHAMELA_HOSTS,
        allow_custom=allow_custom,
    )


def validate_wos_database_id(raw: Optional[str]) -> str:
    """Validate and uppercase a Web of Science database ID, returning '' when unset."""
    cleaned = (raw or "").strip()
    if not cleaned:
        return ""
    if not is_valid_env_value(cleaned):
        raise ValueError(f"Invalid Web of Science database ID placeholder: {cleaned!r}")
    if not _WOS_DB_ID_RE.fullmatch(cleaned):
        raise ValueError(
            f"Invalid Web of Science database ID {cleaned!r}: expected 2-16 alphanumeric, '_' or '-' characters."
        )
    return cleaned.upper()
