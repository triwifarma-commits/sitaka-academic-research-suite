"""Environment loader and static catalog of all 25 academic providers."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Optional


def _parse_dotenv_line(raw: str) -> Optional[tuple[str, str]]:
    """Parse a single .env line handling inline comments, symmetric quotes, and empty strings."""
    line = raw.strip()
    if not line or line.startswith("#") or "=" not in line:
        return None
    k, v = line.split("=", 1)
    k = k.strip()
    if k.startswith("export "):
        k = k[7:].strip()
    if not k:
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
                    inner = inner.replace('\\"', '"').replace("\\\\", "\\")
                return k, inner

    if "#" in v:
        v = v.split("#", 1)[0]
    return k, v.strip()


parse_dotenv_line = _parse_dotenv_line


def _fallback_load_dotenv(dotenv_path: Optional[Path] = None, override: bool = False) -> bool:
    """Zero-dependency .env loader supporting inline comments, symmetric quotes, and empty values."""
    if not dotenv_path or not Path(dotenv_path).is_file():
        return False
    for raw in Path(dotenv_path).read_text(encoding="utf-8").splitlines():
        parsed = _parse_dotenv_line(raw)
        if not parsed:
            continue
        k, v = parsed
        if override or k not in os.environ:
            os.environ[k] = v
    return True


try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - zero-dependency fallback
    load_dotenv = _fallback_load_dotenv

from .models import ProviderSpec


PLACEHOLDER_MARKERS = (
    "your_",
    "replace_me",
    "changeme",
    "example.com",
)
_XXX_PLACEHOLDER_RE = re.compile(r"^x{3,}$")


def load_env(env_path: Optional[Path] = None, override: bool = False) -> Optional[Path]:
    """Load .env from all existing candidates (explicit -> CWD -> ~/.config -> repo) without early-return."""
    raw_candidates: list[Path] = []
    if env_path:
        raw_candidates.append(Path(env_path))
    raw_candidates.append(Path.cwd() / ".env")
    raw_candidates.append(Path.home() / ".config" / "sitaka-research" / ".env")
    raw_candidates.append(Path(__file__).resolve().parents[2] / ".env")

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

    existing = [path for path in candidates if path.is_file()]
    if not existing:
        return None

    iter_paths = reversed(existing) if override else existing
    for path in iter_paths:
        load_dotenv(dotenv_path=path, override=override)
    return existing[0]


def is_valid_env_value(value: Optional[str]) -> bool:
    """Return True if an env var is non-empty and not a placeholder."""
    if not value:
        return False
    lowered = value.strip().lower()
    if not lowered:
        return False
    if _XXX_PLACEHOLDER_RE.match(lowered):
        return False
    return not any(marker in lowered for marker in PLACEHOLDER_MARKERS)


def get_env(name: str, default: str = "") -> str:
    val = os.getenv(name, "").strip()
    return val if is_valid_env_value(val) else default


def get_tier_mode(override: Optional[str] = None) -> str:
    """Return normalized global tier mode: 'free', 'balanced', or 'full'."""
    raw = (override if override is not None else get_env("SITAKA_TIER_MODE", "balanced")).strip().lower()
    return raw if raw in ("free", "balanced", "full") else "balanced"


PROVIDER_SPECS: tuple[ProviderSpec, ...] = (
    # --- Tier 1: Free / Polite / Public Pool (18 Providers) ---
    ProviderSpec(
        id="openalex",
        name="OpenAlex",
        tier="free",
        base_url="https://api.openalex.org/works",
        env_vars=("OPENALEX_API_KEY", "OPENALEX_EMAIL"),
        requires_key=False,
        recommends_email=True,
        access_model="free_no_key",
        paid_branches=("pay_as_you_go",),
        signup_url="https://help.openalex.org/api/authentication/",
        description="Open catalog of 300M+ scholarly works (CC0). Free API key raises daily budget 10x.",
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
        signup_url="https://arxiv.org/help/api/",
        description="Open-access preprints in CS, Physics, Math, and Quantitative fields.",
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
        description="Phase-2 DOI->OA PDF enricher (/v2/<doi>, email required; /v2/search retired 410).",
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
        description="Biomedical and life sciences literature & full-text articles.",
    ),
    ProviderSpec(
        id="doaj",
        name="DOAJ",
        tier="free",
        base_url="https://doaj.org/api/search/articles",
        env_vars=(),
        requires_key=False,
        access_model="free_no_key",
        signup_url="https://doaj.org/api/docs",
        description="Directory of Open Access Journals peer-reviewed articles.",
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
        base_url="https://api.openaire.eu/search/publications",
        env_vars=(),
        requires_key=False,
        access_model="free_no_key",
        signup_url="https://develop.openaire.eu/",
        description="European open-science research graph and institutional repositories.",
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
        description="Education Resources Information Center database.",
    ),
    ProviderSpec(
        id="hal",
        name="HAL Open Science",
        tier="free",
        base_url="https://api.archives-ouvertes.fr/search/",
        env_vars=(),
        requires_key=False,
        access_model="free_no_key",
        signup_url="https://api.archives-ouvertes.fr/docs/search",
        description="French & international multidisciplinary open archive.",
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
        description="CERN open research repository. Free search (max 25/page); optional token raises limit to 100/page.",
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
        description="Biology and health sciences preprint servers.",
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
        description="MEDLINE & biomedical literature. Free 3 req/s without key; optional free NCBI_API_KEY raises to 10 req/s.",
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
        description="Free public pool without key; dedicated API key signup requires institutional email.",
    ),
    # --- Tier 2: Free-Tier / Freemium API Key (3 Providers) ---
    ProviderSpec(
        id="core",
        name="CORE",
        tier="free_key",
        base_url="https://api.core.ac.uk/v3/search/works",
        env_vars=("CORE_API_KEY",),
        requires_key=True,
        access_model="freemium_key",
        paid_branches=("supporting_institution", "vip"),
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
        signup_url="https://scixplorer.org/scixhelp/api-scix/",
        description="SciX / NASA ADS astrophysics, physics & general science portal (5,000 req/day free key).",
    ),
    # --- Tier 3: Freemium / Institutional / Commercial / Paid-Only (4 Providers) ---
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
        description="Free dev key for STANDARD metadata search; complete abstract/full-text needs institutional license.",
    ),
    ProviderSpec(
        id="springer_nature",
        name="Springer Nature",
        tier="commercial",
        base_url="https://api.springernature.com/meta/v2/json",
        env_vars=("SPRINGER_API_KEY",),
        requires_key=True,
        access_model="freemium_key",
        paid_branches=("openaccess", "tdm", "pharma"),
        signup_url="https://dev.springernature.com/",
        description="Free tier covers Metadata API v2 only; openaccess/TDM endpoints require separate paid/OA entitlement.",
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
        signup_url="https://developer.ieee.org/",
        description="Requires institutional/company email to register key; full-text requests are chargeable.",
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
        description="Freemium Google Scholar via SerpAPI (100 free searches/month; paid plans above quota).",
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
        description="Strictly paid Clarivate subscription (WoS API Expanded & InCites companion API).",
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
        description="Open DOI registry for research datasets, preprints, software, and publications.",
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
        description="Open-access peer-reviewed science & medicine journals via Public Library of Science API.",
    ),
    ProviderSpec(
        id="pmc",
        name="PubMed Central (PMC OA)",
        tier="free",
        base_url="https://eutils.ncbi.nlm.nih.gov/entrez/eutils",
        env_vars=("NCBI_API_KEY", "NCBI_EMAIL"),
        requires_key=False,
        access_model="free_no_key",
        signup_url="https://pmc.ncbi.nlm.nih.gov/tools/developers/",
        description="Free full-text open-access archive via NCBI PMC (3 req/s free; optional NCBI_API_KEY 10 req/s).",
    ),
    ProviderSpec(
        id="opencitations",
        name="OpenCitations",
        tier="free",
        base_url="https://api.opencitations.net/index/v2/citation-count",
        env_vars=(),
        requires_key=False,
        access_model="free_no_key",
        signup_url="https://opencitations.net/index/api/v2",
        description="Phase-2 DOI->citation count enricher using open scholarly citation graph.",
    ),
)

PROVIDER_SPECS_BY_ID: dict[str, ProviderSpec] = {spec.id: spec for spec in PROVIDER_SPECS}
