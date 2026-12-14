"""Unit tests for the 25-provider registry, config loader, CLI, and provider edge cases."""

import asyncio
import datetime
import io
import json
from pathlib import Path

import httpx

from sitaka_research import cli
from sitaka_research.config import (
    PROVIDER_SPECS,
    _fallback_load_dotenv,
    is_valid_env_value,
    load_env,
)
from sitaka_research.models import PaperRecord
from sitaka_research.providers.registry import (
    PROVIDERS,
    deduplicate_papers,
    get_provider,
    list_provider_statuses,
)


def test_exactly_25_providers_registered() -> None:
    assert len(PROVIDER_SPECS) == 25
    assert len(PROVIDERS) == 25
    assert set(PROVIDERS.keys()) == {spec.id for spec in PROVIDER_SPECS}


def test_provider_statuses_metadata() -> None:
    statuses = list_provider_statuses()
    assert len(statuses) == 25
    for row in statuses:
        assert row["status"] in {"READY", "NEEDS_EMAIL", "NEEDS_API_KEY"}
        assert row["signup_url"].startswith("https://")


def test_keyed_provider_skips_gracefully_when_missing_key(monkeypatch) -> None:
    monkeypatch.delenv("SCOPUS_API_KEY", raising=False)
    scopus = get_provider("scopus")
    assert not scopus.is_configured()
    result = asyncio.run(scopus.safe_search("machine learning", limit=2))
    assert result.status == "skipped_missing_key"
    assert "SCOPUS_API_KEY" in result.message
    assert "dev.elsevier.com" in result.message


def test_deduplicate_papers_by_doi_and_title() -> None:
    p1 = PaperRecord(title="AI Safety", provider="openalex", doi="https://doi.org/10.1000/ABC")
    p2 = PaperRecord(title="AI Safety (Duplicate)", provider="crossref", doi="10.1000/abc")
    p3 = PaperRecord(title="  ai   safety  ", provider="arxiv")
    p4 = PaperRecord(title="Distinct Paper", provider="dblp")
    unique = deduplicate_papers([p1, p2, p3, p4])
    assert len(unique) == 2
    assert [p.provider for p in unique] == ["openalex", "dblp"]


def test_is_valid_env_value_placeholder_regex() -> None:
    assert not is_valid_env_value("")
    assert not is_valid_env_value("   ")
    assert not is_valid_env_value("xxx")
    assert not is_valid_env_value("XXXX")
    assert not is_valid_env_value("your_api_key_here")
    assert not is_valid_env_value("researcher@example.com")
    assert is_valid_env_value("sk_live_abcxxx123")


def test_fallback_load_dotenv_edge_cases(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("SITAKA_TEST_INLINE", raising=False)
    monkeypatch.delenv("SITAKA_TEST_QUOTED", raising=False)
    monkeypatch.delenv("SITAKA_TEST_EMPTY", raising=False)
    monkeypatch.delenv("SITAKA_TEST_EMPTY_UNQUOTED", raising=False)
    monkeypatch.delenv("SITAKA_TEST_SINGLE", raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "# full line comment",
                "SITAKA_TEST_INLINE=abc123 # trailing inline comment",
                'SITAKA_TEST_QUOTED="hello # world" # comment after quote',
                "SITAKA_TEST_SINGLE='single # kept' # trailing",
                'SITAKA_TEST_EMPTY=""',
                "SITAKA_TEST_EMPTY_UNQUOTED=",
            ]
        ),
        encoding="utf-8",
    )

    assert _fallback_load_dotenv(env_file, override=False) is True
    assert monkeypatch.setenv or True
    import os

    assert os.environ["SITAKA_TEST_INLINE"] == "abc123"
    assert os.environ["SITAKA_TEST_QUOTED"] == "hello # world"
    assert os.environ["SITAKA_TEST_SINGLE"] == "single # kept"
    assert os.environ["SITAKA_TEST_EMPTY"] == ""
    assert os.environ["SITAKA_TEST_EMPTY_UNQUOTED"] == ""

    env_file.write_text("SITAKA_TEST_INLINE=updated_val\n", encoding="utf-8")
    _fallback_load_dotenv(env_file, override=False)
    assert os.environ["SITAKA_TEST_INLINE"] == "abc123"
    _fallback_load_dotenv(env_file, override=True)
    assert os.environ["SITAKA_TEST_INLINE"] == "updated_val"


def test_load_env_loads_multiple_candidates_and_supports_override(tmp_path: Path, monkeypatch) -> None:
    import os

    monkeypatch.delenv("SITAKA_CWD_ONLY", raising=False)
    monkeypatch.delenv("SITAKA_EXPLICIT_ONLY", raising=False)
    monkeypatch.delenv("SITAKA_SHARED_KEY", raising=False)

    cwd_dir = tmp_path / "cwd_proj"
    cwd_dir.mkdir()
    (cwd_dir / ".env").write_text(
        "SITAKA_CWD_ONLY=from_cwd\nSITAKA_SHARED_KEY=cwd_val\n",
        encoding="utf-8",
    )
    explicit_env = tmp_path / "explicit.env"
    explicit_env.write_text(
        "SITAKA_EXPLICIT_ONLY=from_explicit\nSITAKA_SHARED_KEY=explicit_val\n",
        encoding="utf-8",
    )

    monkeypatch.chdir(cwd_dir)
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "fake_home")

    loaded = load_env(explicit_env, override=False)
    assert loaded == explicit_env
    assert os.environ["SITAKA_EXPLICIT_ONLY"] == "from_explicit"
    assert os.environ["SITAKA_CWD_ONLY"] == "from_cwd"
    assert os.environ["SITAKA_SHARED_KEY"] == "explicit_val"

    explicit_env.write_text("SITAKA_SHARED_KEY=explicit_new\n", encoding="utf-8")
    load_env(explicit_env, override=True)
    assert os.environ["SITAKA_SHARED_KEY"] == "explicit_new"


def test_pubmed_runs_free_without_key_and_respects_email_and_key(monkeypatch) -> None:
    seen_params: list[dict[str, str]] = []
    sample_xml = """<?xml version="1.0" ?>
    <PubmedArticleSet>
      <PubmedArticle>
        <MedlineCitation>
          <PMID>12345</PMID>
          <Article>
            <Journal>
              <JournalIssue><PubDate><Year>2025</Year></PubDate></JournalIssue>
              <Title>J Med Test</Title>
            </Journal>
            <ArticleTitle>PubMed Free Test</ArticleTitle>
            <Abstract>
              <AbstractText Label="BACKGROUND">Full abstract text.</AbstractText>
            </Abstract>
            <AuthorList>
              <Author><LastName>Doe</LastName><Initials>J</Initials></Author>
            </AuthorList>
          </Article>
        </MedlineCitation>
        <PubmedData>
          <ArticleIdList>
            <ArticleId IdType="doi">10.1000/pm</ArticleId>
            <ArticleId IdType="pmc">PMC987654</ArticleId>
          </ArticleIdList>
        </PubmedData>
      </PubmedArticle>
    </PubmedArticleSet>"""

    def handler(request: httpx.Request) -> httpx.Response:
        seen_params.append(dict(request.url.params))
        if request.url.path.endswith("esearch.fcgi"):
            return httpx.Response(200, json={"esearchresult": {"idlist": ["12345"]}})
        return httpx.Response(200, text=sample_xml)

    monkeypatch.delenv("NCBI_API_KEY", raising=False)
    monkeypatch.delenv("NCBI_EMAIL", raising=False)
    pubmed = get_provider("pubmed")
    assert pubmed.is_configured() is True

    async def run_once():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await pubmed.search("test", 5, client)

    papers = asyncio.run(run_once())
    assert len(papers) == 1
    assert papers[0].title == "PubMed Free Test"
    assert papers[0].authors == ["Doe J"]
    assert papers[0].year == 2025
    assert papers[0].venue == "J Med Test"
    assert papers[0].abstract == "BACKGROUND: Full abstract text."
    assert papers[0].normalized_doi() == "10.1000/pm"
    assert papers[0].pdf_url == "https://pmc.ncbi.nlm.nih.gov/articles/PMC987654/pdf/"
    assert papers[0].open_access is True
    assert all("api_key" not in p for p in seen_params)
    assert all(p.get("tool") == "SitakaResearch" for p in seen_params)

    seen_params.clear()
    monkeypatch.setenv("NCBI_EMAIL", "researcher@univ.edu")
    asyncio.run(run_once())
    assert all("api_key" not in p for p in seen_params)
    assert all(p.get("email") == "researcher@univ.edu" for p in seen_params)

    seen_params.clear()
    monkeypatch.setenv("NCBI_API_KEY", "ncbi_secret_key")
    asyncio.run(run_once())
    assert all(p.get("api_key") == "ncbi_secret_key" for p in seen_params)


def test_springer_api_mode_and_dict_abstract(monkeypatch) -> None:
    urls_called: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        urls_called.append(str(request.url).split("?")[0])
        return httpx.Response(
            200,
            json={
                "records": [
                    {
                        "title": "OA Paper",
                        "creators": [{"creator": "Alice"}],
                        "publicationDate": "2025-05-01",
                        "doi": "10.1007/test",
                        "publicationName": "Springer OA",
                        "abstract": {"h1": "Abstract", "p": ["First para.", "Second para."]},
                        "url": [{"value": "https://link.springer.com/1"}],
                        "openaccess": "true",
                    }
                ]
            },
        )

    monkeypatch.setenv("SPRINGER_API_KEY", "sp_key_123")
    monkeypatch.setenv("SPRINGER_API_MODE", "openaccess")
    springer = get_provider("springer_nature")

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await springer.search("ai", 3, client)

    papers = asyncio.run(run())
    assert urls_called == ["https://api.springernature.com/openaccess/json"]
    assert len(papers) == 1
    assert papers[0].abstract == "First para. Second para."
    assert papers[0].open_access is True

    urls_called.clear()
    monkeypatch.setenv("SPRINGER_API_MODE", "meta")
    asyncio.run(run())
    assert urls_called == ["https://api.springernature.com/meta/v2/json"]


def test_core_api_endpoint_branching(monkeypatch) -> None:
    urls_called: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        urls_called.append(str(request.url).split("?")[0])
        return httpx.Response(200, json={"results": []})

    monkeypatch.setenv("CORE_API_KEY", "core_key_123")
    monkeypatch.setenv("CORE_API_ENDPOINT", "outputs")
    core = get_provider("core")

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await core.search("ai", 3, client)

    asyncio.run(run())
    assert urls_called == ["https://api.core.ac.uk/v3/search/outputs/"]

    urls_called.clear()
    monkeypatch.setenv("CORE_API_ENDPOINT", "works")
    asyncio.run(run())
    assert urls_called == ["https://api.core.ac.uk/v3/search/works/"]


def test_core_keyed_tier_requires_key_and_runs_with_key(monkeypatch) -> None:
    auth_headers: list[str] = []
    seen_limits: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        auth_headers.append(request.headers.get("authorization", ""))
        seen_limits.append(request.url.params.get("limit", ""))
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "title": "CORE Keyed Paper",
                        "authors": [{"name": "Ada L."}],
                        "yearPublished": 2024,
                        "doi": "",
                        "publisher": "Fallback Pub",
                        "journals": [{"title": "Journal of Open Science"}],
                        "downloadUrl": "",
                        "links": [
                            {"type": "display", "url": "https://core.ac.uk/works/123"},
                            {"type": "download", "url": "https://core.ac.uk/download/123.pdf"},
                        ],
                        "citationCount": 19,
                    }
                ]
            },
        )

    monkeypatch.delenv("CORE_API_KEY", raising=False)
    core = get_provider("core")
    assert core.spec.tier == "free_key"
    assert core.spec.mcp_template == "mcp/paper-search-mcp.json"
    assert not core.is_configured()
    assert core.status() == "NEEDS_API_KEY"

    monkeypatch.setenv("CORE_API_KEY", "core_test_key")
    assert core.is_configured()
    assert core.status() == "READY"

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await core.search("open access", 500, client)

    papers = asyncio.run(run())
    assert len(papers) == 1
    assert papers[0].title == "CORE Keyed Paper"
    assert papers[0].authors == ["Ada L."]
    assert papers[0].doi is None
    assert papers[0].venue == "Journal of Open Science"
    assert papers[0].url == "https://core.ac.uk/works/123"
    assert papers[0].pdf_url == "https://core.ac.uk/download/123.pdf"
    assert papers[0].citations == 19
    assert papers[0].open_access is True
    assert seen_limits == ["100"]
    assert auth_headers == ["Bearer core_test_key"]


def test_semantic_scholar_and_crossref_branch_modes(monkeypatch) -> None:
    s2_headers: list[str] = []

    def s2_handler(request: httpx.Request) -> httpx.Response:
        s2_headers.append(request.headers.get("x-api-key", ""))
        return httpx.Response(200, json={"data": [{"title": "S2 Paper", "year": 2024}]})

    # Public/auto without key runs free
    monkeypatch.delenv("SEMANTIC_SCHOLAR_API_KEY", raising=False)
    monkeypatch.setenv("SEMANTIC_SCHOLAR_MODE", "auto")
    s2 = get_provider("semantic_scholar")
    assert s2.is_configured()

    async def run_s2():
        async with httpx.AsyncClient(transport=httpx.MockTransport(s2_handler)) as client:
            return await s2.search("llm", 2, client)

    assert len(asyncio.run(run_s2())) == 1
    assert s2_headers == [""]

    # Mode 'key' requires API key
    monkeypatch.setenv("SEMANTIC_SCHOLAR_MODE", "key")
    assert not s2.is_configured()
    assert s2.status() == "NEEDS_API_KEY"

    # Mode 'public' omits key even if key exists
    monkeypatch.setenv("SEMANTIC_SCHOLAR_API_KEY", "s2_secret")
    monkeypatch.setenv("SEMANTIC_SCHOLAR_MODE", "public")
    s2_headers.clear()
    asyncio.run(run_s2())
    assert s2_headers == [""]

    # Crossref 'polite' skips Plus header even if key exists
    cr_headers: list[str] = []

    def cr_handler(request: httpx.Request) -> httpx.Response:
        cr_headers.append(request.headers.get("crossref-api-key", ""))
        return httpx.Response(200, json={"message": {"items": [{"title": ["CR Paper"]}]}})

    monkeypatch.setenv("CROSSREF_EMAIL", "test@uni.ac.id")
    monkeypatch.setenv("CROSSREF_PLUS_API_KEY", "plus_secret")
    monkeypatch.setenv("CROSSREF_MODE", "polite")
    cr = get_provider("crossref")

    async def run_cr():
        async with httpx.AsyncClient(transport=httpx.MockTransport(cr_handler)) as client:
            return await cr.search("llm", 2, client)

    asyncio.run(run_cr())
    assert cr_headers == [""]


def test_search_all_tier_mode_free_skips_paid_providers(monkeypatch) -> None:
    from sitaka_research.providers.registry import search_all

    monkeypatch.setenv("SCOPUS_API_KEY", "scopus_secret")
    _, results = asyncio.run(
        search_all("ai", limit_per_provider=1, provider_ids=["scopus"], tier_mode="free")
    )
    assert len(results) == 1
    assert results[0].status == "skipped_missing_key"
    assert "free" in results[0].message.lower()


def test_nasa_ads_scix_default_and_base_url_branching(monkeypatch) -> None:
    urls_called: list[str] = []
    seen_fl: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        urls_called.append(str(request.url).split("?")[0])
        seen_fl.append(request.url.params.get("fl", ""))
        return httpx.Response(
            200,
            json={
                "response": {
                    "docs": [
                        {
                            "title": ["SciX Cosmology Paper"],
                            "author": ["Doe, J."],
                            "year": "2025",
                            "bibcode": "2025ApJ...1..1D",
                            "citation_count": 42,
                            "esources": ["EPRINT_PDF", "PUB_HTML"],
                            "property": ["ARTICLE", "OPENACCESS", "REFEREED"],
                        }
                    ]
                }
            },
        )

    monkeypatch.setenv("NASA_ADS_API_KEY", "ads_secret")
    monkeypatch.delenv("NASA_ADS_BASE_URL", raising=False)
    ads = get_provider("nasa_ads")
    assert ads.spec.mcp_template == "mcp/scix-mcp.json"

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await ads.search("cosmology", 2, client)

    papers = asyncio.run(run())
    assert urls_called == ["https://api.scixplorer.org/v1/search/query"]
    assert "esources" in seen_fl[0]
    assert "property" in seen_fl[0]
    assert papers[0].url == "https://scixplorer.org/abs/2025ApJ...1..1D/abstract"
    assert papers[0].pdf_url == "https://scixplorer.org/link_gateway/2025ApJ...1..1D/EPRINT_PDF"
    assert papers[0].open_access is True
    assert papers[0].citations == 42

    urls_called.clear()
    monkeypatch.setenv("NASA_ADS_BASE_URL", "adsabs")
    papers = asyncio.run(run())
    assert urls_called == ["https://api.adsabs.harvard.edu/v1/search/query"]
    assert papers[0].url == "https://ui.adsabs.harvard.edu/abs/2025ApJ...1..1D/abstract"
    assert papers[0].pdf_url == "https://ui.adsabs.harvard.edu/link_gateway/2025ApJ...1..1D/EPRINT_PDF"


def test_scopus_high_citations_and_empty_result_entry(monkeypatch) -> None:
    seen_calls: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_calls.append({"params": dict(request.url.params), "headers": dict(request.headers)})
        return httpx.Response(
            200,
            json={
                "search-results": {
                    "entry": [
                        {"error": "Result set was empty"},
                        {
                            "dc:title": "Landmark Paper",
                            "dc:creator": "Vaswani A.",
                            "author": [{"authname": "Vaswani A."}, {"authname": "Shazeer N."}],
                            "prism:coverDate": "2017-06-12",
                            "prism:doi": "10.5555/landmark",
                            "prism:publicationName": "NeurIPS",
                            "prism:url": "https://api.elsevier.com/1",
                            "dc:description": "Full abstract in COMPLETE view.",
                            "openaccess": "1",
                            "openaccessFlag": True,
                            "link": [
                                {"@ref": "self", "@href": "https://api.elsevier.com/1"},
                                {"@ref": "scopus", "@href": "https://www.scopus.com/inward/record.uri?scp=1"},
                            ],
                            "citedby-count": "123456",
                        },
                    ]
                }
            },
        )

    monkeypatch.setenv("SCOPUS_API_KEY", "scopus_key_123")
    monkeypatch.delenv("SCOPUS_INSTTOKEN", raising=False)
    scopus = get_provider("scopus")

    async def run(q: str = "attention", limit: int = 100):
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await scopus.search(q, limit, client)

    papers = asyncio.run(run())
    assert len(papers) == 1
    assert seen_calls[0]["params"]["query"] == "TITLE-ABS-KEY(attention)"
    assert seen_calls[0]["params"]["count"] == "25"
    assert "view" not in seen_calls[0]["params"]
    assert papers[0].title == "Landmark Paper"
    assert papers[0].citations == 123456
    assert papers[0].open_access is True
    assert papers[0].url == "https://www.scopus.com/inward/record.uri?scp=1"

    monkeypatch.setenv("SCOPUS_INSTTOKEN", "inst_tok_456")
    papers_complete = asyncio.run(run(q="TITLE(transformers)", limit=5))
    assert seen_calls[1]["params"]["query"] == "TITLE(transformers)"
    assert seen_calls[1]["params"]["view"] == "COMPLETE"
    assert seen_calls[1]["headers"]["x-els-insttoken"] == "inst_tok_456"
    assert papers_complete[0].authors == ["Vaswani A.", "Shazeer N."]
    assert papers_complete[0].abstract == "Full abstract in COMPLETE view."


def test_doaj_url_encodes_query_and_biorxiv_dynamic_dates() -> None:
    captured_paths: list[str] = []

    def doaj_handler(request: httpx.Request) -> httpx.Response:
        captured_paths.append(request.url.raw_path.decode("ascii"))
        return httpx.Response(200, json={"results": []})

    doaj = get_provider("doaj")

    async def run_doaj():
        async with httpx.AsyncClient(transport=httpx.MockTransport(doaj_handler)) as client:
            return await doaj.search("AI & health/care", 2, client)

    asyncio.run(run_doaj())
    assert "AI%20%26%20health%2Fcare" in captured_paths[0]

    biorxiv_urls: list[str] = []

    def biorxiv_handler(request: httpx.Request) -> httpx.Response:
        biorxiv_urls.append(str(request.url))
        return httpx.Response(200, json={"collection": []})

    biorxiv = get_provider("biorxiv")

    async def run_biorxiv():
        async with httpx.AsyncClient(transport=httpx.MockTransport(biorxiv_handler)) as client:
            return await biorxiv.search("genomics", 2, client)

    asyncio.run(run_biorxiv())
    today = datetime.date.today()
    expected_start = (today - datetime.timedelta(days=365)).isoformat()
    assert f"/{expected_start}/{today.isoformat()}/0" in biorxiv_urls[0]


def test_crossref_and_openaire_defensive_empty_fields() -> None:
    def crossref_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "message": {
                    "items": [
                        {
                            "title": "String Title",
                            "author": None,
                            "issued": {"date-parts": []},
                            "container-title": [],
                        }
                    ]
                }
            },
        )

    def openaire_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "id": "doi_dedup___::1",
                        "mainTitle": "OpenAIRE Graph v2 Result",
                        "authors": [{"fullName": "Single Author"}],
                        "publicationDate": None,
                        "pids": None,
                        "descriptions": None,
                        "container": None,
                        "bestAccessRight": {"label": "OPEN"},
                        "instances": None,
                    }
                ]
            },
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(crossref_handler)) as c1:
            cr_papers = await get_provider("crossref").search("x", 2, c1)
        async with httpx.AsyncClient(transport=httpx.MockTransport(openaire_handler)) as c2:
            oa_papers = await get_provider("openaire").search("x", 2, c2)
        return cr_papers, oa_papers

    cr_papers, oa_papers = asyncio.run(run())
    assert cr_papers[0].title == "String Title"
    assert cr_papers[0].year is None
    assert cr_papers[0].authors == []
    assert oa_papers[0].title == "OpenAIRE Graph v2 Result"
    assert oa_papers[0].authors == ["Single Author"]
    assert oa_papers[0].open_access is True


def test_cmd_list_providers_calls_load_env(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("SCOPUS_API_KEY", raising=False)
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text("SCOPUS_API_KEY=real_scopus_key_123\n", encoding="utf-8")
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "fake_home")

    buf = io.StringIO()
    monkeypatch.setattr(cli.console, "file", buf)
    rc = cli.cmd_list_providers()
    assert rc == 0
    assert "scopus" in buf.getvalue()
    assert get_provider("scopus").status() == "READY"


def test_providers_handle_explicit_null_json_arrays(monkeypatch) -> None:
    def pmc_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("esearch.fcgi"):
            return httpx.Response(200, json={"esearchresult": {"idlist": ["999"]}})
        return httpx.Response(
            200,
            text=(
                "<pmc-articleset><article><front><article-meta>"
                "<article-id pub-id-type='pmc'>PMC999</article-id>"
                "<title-group><article-title>Null Arrays Paper</article-title></title-group>"
                "<contrib-group/>"
                "</article-meta></front></article></pmc-articleset>"
            ),
        )

    def pubmed_empty_xml_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("esearch.fcgi"):
            return httpx.Response(200, json={"esearchresult": {"idlist": ["999"]}})
        return httpx.Response(
            200,
            text="<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>999</PMID><Article><ArticleTitle>XML Minimal Paper</ArticleTitle></Article></MedlineCitation></PubmedArticle></PubmedArticleSet>",
        )

    def doaj_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "bibjson": {
                            "title": "DOAJ Nulls",
                            "author": None,
                            "identifier": None,
                            "link": None,
                            "journal": None,
                        }
                    }
                ]
            },
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(pmc_handler)) as c1:
            pmc_res = await get_provider("pmc").search("x", 2, c1)
        async with httpx.AsyncClient(transport=httpx.MockTransport(pubmed_empty_xml_handler)) as c2:
            pm = await get_provider("pubmed").search("x", 2, c2)
        async with httpx.AsyncClient(transport=httpx.MockTransport(doaj_handler)) as c3:
            dj = await get_provider("doaj").search("x", 2, c3)
        return pmc_res, pm, dj

    pmc_res, pm, dj = asyncio.run(run())
    assert pmc_res[0].title == "Null Arrays Paper"
    assert pmc_res[0].authors == []
    assert pm[0].title == "XML Minimal Paper"
    assert pm[0].authors == []
    assert dj[0].title == "DOAJ Nulls"
    assert dj[0].authors == []


def test_access_model_and_institutional_email_metadata(monkeypatch) -> None:
    openalex = get_provider("openalex").spec
    crossref = get_provider("crossref")
    arxiv = get_provider("arxiv").spec
    unpaywall = get_provider("unpaywall").spec
    europe_pmc = get_provider("europe_pmc").spec
    doaj = get_provider("doaj")
    dblp = get_provider("dblp").spec
    openaire = get_provider("openaire")
    ieee = get_provider("ieee_xplore").spec
    s2 = get_provider("semantic_scholar").spec
    springer = get_provider("springer_nature").spec
    assert openalex.access_model == "free_no_key"
    assert openalex.recommends_email is False
    assert openalex.mcp_template == "mcp/openalex-mcp.json"
    assert arxiv.access_model == "free_no_key"
    assert arxiv.requires_key is False
    assert arxiv.recommends_email is False
    assert arxiv.mcp_template == "mcp/arxiv-mcp.json"
    assert unpaywall.access_model == "free_no_key"
    assert unpaywall.requires_key is False
    assert unpaywall.recommends_email is True
    assert europe_pmc.access_model == "free_no_key"
    assert europe_pmc.requires_key is False
    assert europe_pmc.recommends_email is False
    assert doaj.spec.access_model == "free_no_key"
    assert doaj.spec.requires_key is False
    monkeypatch.delenv("DOAJ_API_KEY", raising=False)
    assert doaj.status() == "READY"
    assert dblp.access_model == "free_no_key"
    assert dblp.requires_key is False
    assert dblp.recommends_email is False
    assert openaire.spec.access_model == "free_no_key"
    assert openaire.spec.requires_key is False
    assert openaire.status() == "READY"
    assert crossref.spec.access_model == "free_no_key"
    assert crossref.spec.recommends_email is True
    assert "metadata_plus" in crossref.spec.paid_branches
    assert crossref.spec.mcp_template == "mcp/paper-search-mcp.json"
    monkeypatch.setenv("CROSSREF_MODE", "polite")
    monkeypatch.delenv("CROSSREF_EMAIL", raising=False)
    monkeypatch.setenv("CROSSREF_PLUS_API_KEY", "plus_secret_only")
    assert crossref.status() == "NEEDS_EMAIL"
    assert ieee.access_model == "institutional_email_key"
    assert ieee.requires_institutional_email is True
    assert ieee.mcp_template == "mcp/paper-search-mcp.json"
    assert s2.access_model == "free_no_key"
    assert s2.requires_institutional_email is True
    assert springer.access_model == "freemium_key"
    assert "premium_openaccess" in springer.paid_branches
    assert "tdm" in springer.paid_branches


def test_dblp_antibot_html_returns_blocked_status() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            202,
            headers={"content-type": "text/html; charset=utf-8"},
            text="<html><title>Making sure you're not a bot!</title></html>",
        )

    dblp = get_provider("dblp")

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await dblp.safe_search("transformer", 2, client)

    res = asyncio.run(run())
    assert res.status == "blocked"
    assert "anti-bot" in res.message.lower()


def test_unpaywall_phase2_doi_enrichment_in_search_all(monkeypatch) -> None:
    from sitaka_research.providers import registry

    monkeypatch.setenv("UNPAYWALL_EMAIL", "researcher@univ.edu")

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "api.crossref.org" in url:
            return httpx.Response(
                200,
                json={
                    "message": {
                        "items": [
                            {
                                "title": ["Enriched OA Paper"],
                                "DOI": "10.1000/oa-1",
                                "author": [{"given": "Ada", "family": "Lovelace"}],
                            }
                        ]
                    }
                },
            )
        if "api.unpaywall.org/v2/10.1000/oa-1" in url:
            return httpx.Response(
                200,
                json={"best_oa_location": {"url_for_pdf": "https://oa.example.org/paper.pdf"}},
            )
        return httpx.Response(404)

    orig_async_client = httpx.AsyncClient

    def mock_client(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return orig_async_client(*args, **kwargs)

    monkeypatch.setattr(registry.httpx, "AsyncClient", mock_client)
    papers, results = asyncio.run(
        registry.search_all("ada", limit_per_provider=1, provider_ids=["crossref", "unpaywall"])
    )
    assert len(papers) == 1
    assert papers[0].pdf_url == "https://oa.example.org/paper.pdf"
    assert papers[0].open_access is True
    up_res = next(r for r in results if r.provider_id == "unpaywall")
    assert up_res.status == "ok"
    assert "1/1" in up_res.message


def test_new_providers_wos_datacite_plos_pmc_and_opencitations(monkeypatch) -> None:
    from sitaka_research.providers import registry

    wos_spec = get_provider("web_of_science").spec
    scopus_spec = get_provider("scopus").spec
    assert wos_spec.access_model == "paid_only"
    assert scopus_spec.tier == "free_key"

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "api.clarivate.com/api/wos" in url:
            assert request.headers.get("x-apikey") == "wos_secret"
            return httpx.Response(
                200,
                json={
                    "Data": {
                        "Records": {
                            "records": {
                                "REC": [
                                    {
                                        "UID": "WOS:000123",
                                        "static_data": {
                                            "summary": {
                                                "titles": {
                                                    "title": [
                                                        {"type": "item", "content": "WoS Paper"},
                                                        {"type": "source", "content": "Nature"},
                                                    ]
                                                },
                                                "names": {"name": {"full_name": "Smith, A."}},
                                                "pub_info": {"pubyear": 2025},
                                            }
                                        },
                                        "dynamic_data": {
                                            "cluster_related": {
                                                "identifiers": {
                                                    "identifier": {"type": "doi", "value": "10.1000/wos-1"}
                                                }
                                            },
                                            "citation_related": {
                                                "tc_list": {"silo_tc": {"local_count": 42}}
                                            },
                                        },
                                    }
                                ]
                            }
                        }
                    }
                },
            )
        if "api.datacite.org" in url:
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "10.5281/zenodo.1",
                            "attributes": {
                                "doi": "10.5281/zenodo.1",
                                "titles": [{"title": "DataCite Dataset"}],
                                "creators": [{"name": "Doe, J."}],
                                "publicationYear": 2024,
                                "publisher": "Zenodo",
                            },
                        }
                    ]
                },
            )
        if "api.plos.org" in url:
            return httpx.Response(
                200,
                json={
                    "response": {
                        "docs": [
                            {
                                "id": "10.1371/journal.pone.1",
                                "title_display": "PLOS Paper",
                                "author_display": ["Lin, T."],
                                "publication_date": "2023-01-01T00:00:00Z",
                                "journal": "PLOS ONE",
                            }
                        ]
                    }
                },
            )
        if "esearch.fcgi" in url:
            return httpx.Response(200, json={"esearchresult": {"idlist": ["9991"]}})
        if "efetch.fcgi" in url:
            return httpx.Response(
                200,
                text=(
                    "<pmc-articleset><article><front>"
                    "<journal-meta><journal-title-group><journal-title>BMC Bio</journal-title></journal-title-group></journal-meta>"
                    "<article-meta>"
                    "<article-id pub-id-type='pmc'>PMC9991</article-id>"
                    "<article-id pub-id-type='doi'>10.1000/pmc-1</article-id>"
                    "<title-group><article-title>PMC OA Paper</article-title></title-group>"
                    "<contrib-group><contrib contrib-type='author'><name><surname>Lee</surname><given-names>K</given-names></name></contrib></contrib-group>"
                    "<pub-date pub-type='ppub'><year>2024</year></pub-date>"
                    "<abstract><p>Full PMC abstract.</p></abstract>"
                    "</article-meta></front></article></pmc-articleset>"
                ),
            )
        if "api.opencitations.net/index/v2/citation-count/doi:10.1371/journal.pone.1" in url:
            return httpx.Response(200, json=[{"count": "17"}])
        return httpx.Response(404)

    monkeypatch.setenv("WOS_API_KEY", "wos_secret")
    orig_async_client = httpx.AsyncClient

    def mock_client(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return orig_async_client(*args, **kwargs)

    monkeypatch.setattr(registry.httpx, "AsyncClient", mock_client)
    papers, results = asyncio.run(
        registry.search_all(
            "ml",
            limit_per_provider=1,
            provider_ids=["web_of_science", "datacite", "plos", "pmc", "opencitations"],
        )
    )
    by_pid = {p.provider: p for p in papers}
    assert by_pid["web_of_science"].citations == 42
    assert by_pid["datacite"].title == "DataCite Dataset"
    assert by_pid["pmc"].pdf_url == "https://pmc.ncbi.nlm.nih.gov/articles/PMC9991/pdf/"
    assert by_pid["plos"].citations == 17
    oc_res = next(r for r in results if r.provider_id == "opencitations")
    assert oc_res.status == "ok"
    assert "1/" in oc_res.message


def test_arxiv_xml_parsing_doi_journal_ref_and_prefix_query(monkeypatch) -> None:
    seen_queries: list[str] = []
    calls = 0

    xml_body = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
  <entry>
    <id>http://arxiv.org/abs/1706.03762v7</id>
    <published>2017-06-12T17:57:34Z</published>
    <title>Attention Is All You Need</title>
    <summary>Transformer architecture paper.</summary>
    <author><name>Ashish Vaswani</name></author>
    <arxiv:doi>10.48550/arXiv.1706.03762</arxiv:doi>
    <arxiv:journal_ref>NeurIPS 2017</arxiv:journal_ref>
    <link title="pdf" href="https://arxiv.org/pdf/1706.03762v7" rel="related" type="application/pdf"/>
  </entry>
</feed>"""

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        seen_queries.append(request.url.params.get("search_query", ""))
        if calls == 1:
            return httpx.Response(503, headers={"Retry-After": "0"})
        return httpx.Response(200, text=xml_body)

    arxiv = get_provider("arxiv")
    monkeypatch.setattr(arxiv, "delay_seconds", 0.0)
    monkeypatch.setattr(arxiv, "_last_request_at", 0.0)

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            p1 = await arxiv.search("transformer", 2, client)
            p2 = await arxiv.search("ti:attention AND au:vaswani", 2, client)
            return p1, p2

    p1, p2 = asyncio.run(run())
    assert calls == 3  # 1 retry on 503 + 2 successful searches
    assert seen_queries == ["all:transformer", "all:transformer", "ti:attention AND au:vaswani"]
    assert p1[0].normalized_doi() == "10.48550/arxiv.1706.03762"
    assert p1[0].venue == "NeurIPS 2017"
    assert p1[0].pdf_url == "https://arxiv.org/pdf/1706.03762v7"
    assert p2[0].open_access is True


def test_unpaywall_direct_doi_lookup_and_oa_locations_fallback(monkeypatch) -> None:
    from sitaka_research.providers import registry

    monkeypatch.setenv("UNPAYWALL_EMAIL", "researcher@univ.edu")
    seen_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_urls.append(str(request.url))
        if "/v2/10.1038/nature12373" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "title": "Direct Unpaywall Paper",
                    "doi": "10.1038/nature12373",
                    "doi_url": "https://doi.org/10.1038/nature12373",
                    "year": 2013,
                    "journal_name": "Nature",
                    "is_oa": True,
                    "z_authors": [{"given": "Ada", "family": "Lovelace"}],
                    "best_oa_location": {"url": "https://landing.example.org/123", "url_for_pdf": None},
                    "oa_locations": [{"url_for_pdf": "https://repo.example.org/direct.pdf"}],
                },
            )
        return httpx.Response(404)

    orig_async_client = httpx.AsyncClient

    def mock_client(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return orig_async_client(*args, **kwargs)

    monkeypatch.setattr(registry.httpx, "AsyncClient", mock_client)
    papers, results = asyncio.run(
        registry.search_all("https://doi.org/10.1038/nature12373", limit_per_provider=1, provider_ids=["unpaywall"])
    )
    assert len(papers) == 1
    assert papers[0].title == "Direct Unpaywall Paper"
    assert papers[0].authors == ["Ada Lovelace"]
    assert papers[0].venue == "Nature"
    assert papers[0].pdf_url == "https://repo.example.org/direct.pdf"
    assert results[0].status == "ok"

    # Non-DOI query must never hit /v2/search
    papers_kw, _ = asyncio.run(registry.search_all("sea lion", limit_per_provider=1, provider_ids=["unpaywall"]))
    assert papers_kw == []
    assert len(seen_urls) == 1


def test_europe_pmc_core_parsing_abstract_pdf_venue_and_url() -> None:
    seen_params: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_params.append(dict(request.url.params))
        return httpx.Response(
            200,
            json={
                "resultList": {
                    "result": [
                        {
                            "id": "37917583",
                            "source": "MED",
                            "pmcid": "PMC10680139",
                            "doi": "10.1016/j.celrep.2023.113339",
                            "title": "TP53 signaling",
                            "authorString": "",
                            "authorList": {"author": [{"fullName": "Smith J"}]},
                            "journalInfo": {"journal": {"title": "Cell reports"}},
                            "pubYear": "2023",
                            "abstractText": "Detailed  abstract   text.",
                            "isOpenAccess": "Y",
                            "citedByCount": 14,
                            "fullTextUrlList": {
                                "fullTextUrl": [
                                    {
                                        "availabilityCode": "S",
                                        "documentStyle": "pdf",
                                        "url": "https://sub.example.org/locked.pdf",
                                    },
                                    {
                                        "availabilityCode": "OA",
                                        "documentStyle": "pdf",
                                        "url": "https://epmc.example.org/oa.pdf",
                                    },
                                ]
                            },
                        },
                        {
                            "id": "12345",
                            "source": "PMC",
                            "pmcid": "PMC99999",
                            "hasPDF": "Y",
                            "title": "PMCID fallback PDF",
                            "authorString": "Doe A, Roe B",
                            "journalTitle": "Bio Journal",
                            "pubYear": "2024",
                            "isOpenAccess": "N",
                        },
                    ]
                }
            },
        )

    epmc = get_provider("europe_pmc")

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await epmc.search("p53", 2, client)

    papers = asyncio.run(run())
    assert seen_params[0]["resultType"] == "core"
    assert seen_params[0]["format"] == "json"
    assert papers[0].authors == ["Smith J"]
    assert papers[0].venue == "Cell reports"
    assert papers[0].abstract == "Detailed abstract text."
    assert papers[0].url == "https://europepmc.org/article/MED/37917583"
    assert papers[0].pdf_url == "https://epmc.example.org/oa.pdf"
    assert papers[0].citations == 14
    assert papers[1].pdf_url == "https://europepmc.org/articles/PMC99999?pdf=render"
    assert papers[1].open_access is True


def test_doaj_parsing_pdf_link_case_insensitive_doi_and_article_url_fallback() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "id": "abc123",
                        "bibjson": {
                            "title": "DOAJ Article One",
                            "year": "2025",
                            "identifier": [{"type": "DOI", "id": "10.1234/doaj.1"}],
                            "journal": {"title": "Open Sci J"},
                            "author": [{"name": "Ali R"}],
                            "link": [
                                {"type": "fulltext", "content_type": "HTML", "url": "https://journal.org/art/1"},
                                {"type": "fulltext", "content_type": "PDF", "url": "https://journal.org/art/1.pdf"},
                            ],
                        },
                    },
                    {
                        "id": "def456",
                        "bibjson": {
                            "title": "DOAJ Fallback URL",
                            "year": "2024",
                            "identifier": [],
                            "link": [],
                        },
                    },
                ]
            },
        )

    doaj = get_provider("doaj")

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await doaj.search("open science", 2, client)

    papers = asyncio.run(run())
    assert papers[0].normalized_doi() == "10.1234/doaj.1"
    assert papers[0].url == "https://journal.org/art/1"
    assert papers[0].pdf_url == "https://journal.org/art/1.pdf"
    assert papers[1].url == "https://doaj.org/article/def456"


def test_dblp_json_parsing_single_hit_dict_c0_and_ee_open_access() -> None:
    seen_params: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_params.append(dict(request.url.params))
        return httpx.Response(
            200,
            json={
                "result": {
                    "hits": {
                        "hit": {
                            "info": {
                                "title": "Single Hit Paper",
                                "authors": {"author": {"text": "Ashish Vaswani"}},
                                "year": "2017",
                                "venue": "NIPS",
                                "doi": "10.5555/dblp.1",
                                "ee": ["https://papers.nips.cc/paper.pdf"],
                                "access": "open",
                                "url": "https://dblp.org/rec/conf/nips/Vaswani17",
                            }
                        }
                    }
                }
            },
        )

    dblp = get_provider("dblp")

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await dblp.search("attention", 2, client)

    papers = asyncio.run(run())
    assert seen_params[0]["c"] == "0"
    assert len(papers) == 1
    assert papers[0].authors == ["Ashish Vaswani"]
    assert papers[0].pdf_url == "https://papers.nips.cc/paper.pdf"
    assert papers[0].open_access is True


def test_openaire_graph_v2_auth_token_exchange_and_expired_fallback(monkeypatch) -> None:
    seen_auth_headers: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "protocol/openid-connect/token" in url:
            return httpx.Response(200, json={"access_token": "oidc_tok_1", "expires_in": 3600})
        if "getAccessToken" in url:
            return httpx.Response(200, json={"access_token": "refresh_tok_2", "expires_in": 3600})
        auth = request.headers.get("authorization", "")
        seen_auth_headers.append(auth)
        if auth == "Bearer expired_tok":
            return httpx.Response(403, json={"error": "Token invalid"})
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "id": "doi_dedup___::abc",
                        "mainTitle": "European Open Science",
                        "authors": [{"fullName": "Jane Doe"}],
                        "publicationDate": "2025-02-10",
                        "pids": [{"scheme": "doi", "value": "10.1234/oaire.1"}],
                        "container": {"name": "Open Sci Conf"},
                        "descriptions": ["Abstract text here."],
                        "bestAccessRight": {"label": "CLOSED"},
                        "instances": [{"urls": ["https://repo.eu/paper/1"]}],
                    }
                ]
            },
        )

    openaire = get_provider("openaire")

    # 1) Registered Service client_credentials exchange
    monkeypatch.setenv("OPENAIRE_CLIENT_ID", "cid_1")
    monkeypatch.setenv("OPENAIRE_CLIENT_SECRET", "csec_1")
    monkeypatch.delenv("OPENAIRE_REFRESH_TOKEN", raising=False)
    monkeypatch.delenv("OPENAIRE_ACCESS_TOKEN", raising=False)

    async def run_one():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await openaire.search("open science", 1, client)

    p_oidc = asyncio.run(run_one())
    assert seen_auth_headers[-1] == "Bearer oidc_tok_1"
    assert p_oidc[0].normalized_doi() == "10.1234/oaire.1"
    assert p_oidc[0].venue == "Open Sci Conf"
    assert p_oidc[0].abstract == "Abstract text here."
    assert p_oidc[0].url == "https://repo.eu/paper/1"
    assert p_oidc[0].open_access is False

    # 2) Refresh token exchange
    monkeypatch.delenv("OPENAIRE_CLIENT_ID", raising=False)
    monkeypatch.delenv("OPENAIRE_CLIENT_SECRET", raising=False)
    monkeypatch.setenv("OPENAIRE_REFRESH_TOKEN", "my_refresh_tok")
    asyncio.run(run_one())
    assert seen_auth_headers[-1] == "Bearer refresh_tok_2"

    # 3) Expired static access token -> 403 fallback to unauthenticated 60/hr
    monkeypatch.delenv("OPENAIRE_REFRESH_TOKEN", raising=False)
    monkeypatch.setenv("OPENAIRE_ACCESS_TOKEN", "expired_tok")
    p_fallback = asyncio.run(run_one())
    assert seen_auth_headers[-2:] == ["Bearer expired_tok", ""]
    assert p_fallback[0].title == "European Open Science"


def test_eric_fields_auto_and_fulltext_pdf_and_doi() -> None:
    seen_params: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_params.append(dict(request.url.params))
        return httpx.Response(
            200,
            json={
                "response": {
                    "docs": [
                        {
                            "id": "EJ1230460",
                            "title": "Is &quot;Machine Learning&quot; Real Learning?",
                            "author": ["Kodelja, Zdenko"],
                            "description": "An &quot;abstract&quot; about learning.",
                            "publicationdateyear": 2019,
                            "source": "Center for Educational Policy Studies Journal",
                            "e_fulltextauth": 1,
                        },
                        {
                            "id": "EJ1320040",
                            "title": "Machine Learning and Small Data",
                            "author": ["Cui, Zhongmin"],
                            "description": "Small data study.",
                            "publicationdateyear": 2021,
                            "source": "Educational Measurement: Issues and Practice",
                            "url": "http://dx.doi.org/10.1111/emip.12472",
                            "e_fulltextauth": 0,
                        },
                    ]
                }
            },
        )

    eric = get_provider("eric")

    async def run(q: str, limit: int = 5):
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await eric.search(q, limit, client)

    papers = asyncio.run(run("machine learning", limit=5000))
    assert seen_params[0]["search"] == "machine AND learning"
    assert seen_params[0]["rows"] == "2000"
    assert "e_fulltextauth" in seen_params[0]["fields"]
    assert "source" in seen_params[0]["fields"]
    assert "url" in seen_params[0]["fields"]

    assert papers[0].title == 'Is "Machine Learning" Real Learning?'
    assert papers[0].abstract == 'An "abstract" about learning.'
    assert papers[0].venue == "Center for Educational Policy Studies Journal"
    assert papers[0].pdf_url == "https://files.eric.ed.gov/fulltext/EJ1230460.pdf"
    assert papers[0].url == "https://eric.ed.gov/?id=EJ1230460"
    assert papers[0].open_access is True

    assert papers[1].normalized_doi() == "10.1111/emip.12472"
    assert papers[1].url == "http://dx.doi.org/10.1111/emip.12472"
    assert papers[1].pdf_url is None
    assert papers[1].open_access is False

    asyncio.run(run('title:"blended learning"'))
    assert seen_params[1]["search"] == 'title:"blended learning"'


def test_hal_fields_open_access_flag_and_fallbacks() -> None:
    seen_params: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_params.append(dict(request.url.params))
        return httpx.Response(
            200,
            json={
                "response": {
                    "docs": [
                        {
                            "title_s": ["Notice Without Fulltext"],
                            "authFullName_s": ["Alice Martin"],
                            "publicationDateY_i": 2024,
                            "doiId_s": "10.1000/hal.notice",
                            "conferenceTitle_s": "NeurIPS Workshop",
                            "abstract_s": ["Notice abstract."],
                            "uri_s": "https://hal.science/hal-0001v1",
                            "openAccess_bool": False,
                        },
                        {
                            "title_s": "Open File Record",
                            "authFullName_s": "Bob Bernard",
                            "producedDateY_i": 2025,
                            "bookTitle_s": "Handbook of AI",
                            "uri_s": "https://hal.science/hal-0002v1",
                            "files_s": ["https://hal.science/hal-0002/file/paper.pdf"],
                            "openAccess_bool": True,
                        },
                    ]
                }
            },
        )

    hal = get_provider("hal")
    assert hal.spec.mcp_template == "mcp/hal-mcp.json"

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await hal.search("ai", 5000, client)

    papers = asyncio.run(run())
    assert seen_params[0]["rows"] == "1000"
    assert "openAccess_bool" in seen_params[0]["fl"]
    assert "abstract_s" in seen_params[0]["fl"]
    assert papers[0].year == 2024
    assert papers[0].venue == "NeurIPS Workshop"
    assert papers[0].abstract == "Notice abstract."
    assert papers[0].open_access is False
    assert papers[0].pdf_url is None
    assert papers[1].title == "Open File Record"
    assert papers[1].authors == ["Bob Bernard"]
    assert papers[1].venue == "Handbook of AI"
    assert papers[1].pdf_url == "https://hal.science/hal-0002/file/paper.pdf"
    assert papers[1].open_access is True


def test_zenodo_timeout_abstract_pdf_venue_and_size_clamp(monkeypatch) -> None:
    seen_calls: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_calls.append(
            {
                "params": dict(request.url.params),
                "auth": request.headers.get("authorization"),
                "timeout": request.extensions.get("timeout"),
            }
        )
        return httpx.Response(
            200,
            json={
                "hits": {
                    "hits": [
                        {
                            "doi_url": "https://doi.org/10.5281/zenodo.999",
                            "links": {"self_html": "https://zenodo.org/records/999"},
                            "files": [
                                {"key": "archive.zip", "links": {"self": "https://zenodo.org/api/records/999/files/archive.zip/content"}},
                                {"key": "paper.pdf", "links": {"self": "https://zenodo.org/api/records/999/files/paper.pdf/content"}},
                            ],
                            "metadata": {
                                "title": "Zenodo Paper",
                                "doi": "10.5281/zenodo.999",
                                "publication_date": "2025-05-01",
                                "description": "<p>Clean &amp; &quot;readable&quot; abstract.</p>",
                                "access_right": "open",
                                "creators": [{"name": "Doe, Jane"}],
                                "journal": {"title": "Open Science Data Journal"},
                            },
                        },
                        {
                            "doi": "10.5281/zenodo.1000",
                            "links": {},
                            "files": [
                                {"key": "closed.pdf", "links": {"self": "https://zenodo.org/api/records/1000/files/closed.pdf/content"}},
                            ],
                            "metadata": {
                                "title": "Restricted Zenodo Record",
                                "publication_date": "2024",
                                "access_right": "restricted",
                                "creators": [],
                            },
                        },
                    ]
                }
            },
        )

    monkeypatch.delenv("ZENODO_ACCESS_TOKEN", raising=False)
    zenodo = get_provider("zenodo")

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await zenodo.search("ml", 100, client)

    papers = asyncio.run(run())
    assert seen_calls[0]["params"]["size"] == "25"
    assert seen_calls[0]["auth"] is None
    assert seen_calls[0]["timeout"]["read"] == 45.0
    assert papers[0].abstract == 'Clean & "readable" abstract.'
    assert papers[0].pdf_url == "https://zenodo.org/api/records/999/files/paper.pdf/content"
    assert papers[0].venue == "Open Science Data Journal"
    assert papers[0].normalized_doi() == "10.5281/zenodo.999"
    assert papers[0].open_access is True

    assert papers[1].venue == "Zenodo"
    assert papers[1].url == "https://doi.org/10.5281/zenodo.1000"
    assert papers[1].pdf_url is None
    assert papers[1].open_access is False

    monkeypatch.setenv("ZENODO_ACCESS_TOKEN", "zen_tok_123")
    asyncio.run(run())
    assert seen_calls[1]["params"]["size"] == "100"
    assert seen_calls[1]["auth"] == "Bearer zen_tok_123"


def test_biorxiv_pagination_medrxiv_fallback_pdf_and_dedup() -> None:
    seen_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        seen_urls.append(url)
        if "/details/biorxiv/" in url and url.endswith("/0"):
            filler = [
                {"title": f"Other {i}", "abstract": "unrelated", "doi": f"10.1101/x{i}", "version": "1"}
                for i in range(28)
            ]
            return httpx.Response(
                200,
                json={
                    "collection": filler
                    + [
                        {
                            "title": "Deep Learning in Biology",
                            "abstract": "Machine methods for cell biology.",
                            "authors": "Alice A; Bob B",
                            "doi": "10.1101/dup1",
                            "date": "2026-01-10",
                            "version": "1",
                            "server": "biorxiv",
                        },
                        {
                            "title": "Deep Learning in Biology v2",
                            "abstract": "Machine methods updated.",
                            "authors": "Alice A; Bob B",
                            "doi": "10.1101/dup1",
                            "date": "2026-02-10",
                            "version": "2",
                            "server": "biorxiv",
                        },
                    ]
                },
            )
        if "/details/biorxiv/" in url and url.endswith("/30"):
            return httpx.Response(200, json={"collection": []})
        if "/details/medrxiv/" in url and url.endswith("/0"):
            return httpx.Response(
                200,
                json={
                    "collection": [
                        {
                            "title": "Clinical Machine Screening",
                            "abstract": "Rapid learning workflow in ICU.",
                            "authors": "Dr C",
                            "doi": "10.1101/med1",
                            "date": "2026-03-01",
                            "version": "3",
                            "server": "medrxiv",
                        }
                    ]
                },
            )
        return httpx.Response(200, json={"collection": []})

    biorxiv = get_provider("biorxiv")

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await biorxiv.search("machine learning", 3, client)

    papers = asyncio.run(run())
    assert len(papers) == 2
    assert papers[0].venue == "bioRxiv"
    assert papers[0].pdf_url == "https://www.biorxiv.org/content/10.1101/dup1v1.full.pdf"
    assert papers[0].url == "https://www.biorxiv.org/content/10.1101/dup1v1"
    assert papers[1].venue == "medRxiv"
    assert papers[1].pdf_url == "https://www.medrxiv.org/content/10.1101/med1v3.full.pdf"
    assert any("/details/biorxiv/" in u and u.endswith("/30") for u in seen_urls)
    assert any("/details/medrxiv/" in u and u.endswith("/0") for u in seen_urls)


def test_semantic_scholar_429_retry_limit_clamp_and_arxiv_pdf_fallback(monkeypatch) -> None:
    seen_params: list[dict[str, str]] = []
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        seen_params.append(dict(request.url.params))
        if calls == 1:
            return httpx.Response(429, json={"message": "Too Many Requests"})
        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "title": "S2 With ArXiv Fallback",
                        "authors": [{"name": "Ada Lovelace"}],
                        "year": 2025,
                        "venue": "NeurIPS",
                        "abstract": "Abstract.",
                        "externalIds": {"DOI": "10.1000/s2.1", "ArXiv": "2501.00001"},
                        "url": "https://www.semanticscholar.org/paper/abc",
                        "openAccessPdf": None,
                        "isOpenAccess": True,
                        "citationCount": 12,
                    }
                ]
            },
        )

    monkeypatch.setenv("SEMANTIC_SCHOLAR_MODE", "public")
    s2 = get_provider("semantic_scholar")
    monkeypatch.setattr(s2, "retry_delay", 0.0)

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await s2.search("transformers", 500, client)

    papers = asyncio.run(run())
    assert calls == 2
    assert seen_params[0]["limit"] == "100"
    assert "isOpenAccess" in seen_params[0]["fields"]
    assert papers[0].pdf_url == "https://arxiv.org/pdf/2501.00001.pdf"
    assert papers[0].open_access is True
    assert papers[0].citations == 12


def test_springer_hardening_clamp_urls_retry_and_mode_fallback(monkeypatch) -> None:
    calls = 0
    seen_params: list[dict[str, str]] = []
    seen_paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        seen_paths.append(request.url.path)
        seen_params.append(dict(request.url.params))
        if calls == 1:
            return httpx.Response(429, json={"message": "Rate limit exceeded"})
        return httpx.Response(
            200,
            json={
                "records": [
                    {
                        "title": "Springer PDF & HTML Extraction",
                        "creators": [{"creator": "Grace Hopper"}],
                        "publicationDate": "2026-02-10",
                        "doi": "10.1038/s41598-026-00001-0",
                        "publicationName": "Scientific Reports",
                        "abstract": "Plain abstract.",
                        "url": [
                            {"format": "", "platform": "", "value": "http://dx.doi.org/10.1038/s41598-026-00001-0"},
                            {"format": "pdf", "platform": "web", "value": "https://www.nature.com/articles/s41598-026-00001-0.pdf"},
                            {"format": "html", "platform": "web", "value": "https://www.nature.com/articles/s41598-026-00001-0"},
                        ],
                        "openAccess": True,
                    }
                ]
            },
        )

    monkeypatch.setenv("SPRINGER_API_KEY", "sp_test_key")
    monkeypatch.setenv("SPRINGER_API_MODE", "invalid_mode")
    springer = get_provider("springer_nature")
    monkeypatch.setattr(springer, "retry_delay", 0.0)

    async def run(lim: int):
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await springer.search("machine learning", lim, client)

    papers = asyncio.run(run(250))
    assert calls == 2
    assert seen_paths == ["/meta/v2/json", "/meta/v2/json"]
    assert seen_params[0]["p"] == "100"
    assert papers[0].url == "https://www.nature.com/articles/s41598-026-00001-0"
    assert papers[0].pdf_url == "https://www.nature.com/articles/s41598-026-00001-0.pdf"
    assert papers[0].open_access is True

    calls = 0
    seen_params.clear()
    seen_paths.clear()
    monkeypatch.setenv("SPRINGER_API_MODE", "openaccess")
    papers_min = asyncio.run(run(0))
    assert seen_paths == ["/openaccess/json", "/openaccess/json"]
    assert seen_params[0]["p"] == "1"
    assert papers_min[0].open_access is True


def test_ieee_xplore_hardening_max_records_access_type_url_and_retry_429(monkeypatch) -> None:
    calls = 0
    seen_params: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        seen_params.append(dict(request.url.params))
        if calls == 1:
            return httpx.Response(429, headers={"Retry-After": "0"}, json={"message": "Rate limit"})
        return httpx.Response(
            200,
            json={
                "articles": [
                    {
                        "article_number": "6762843",
                        "title": "IEEE Open Grid",
                        "authors": {"authors": [{"full_name": "Nikola Tesla"}, "bad_entry"]},
                        "publication_year": "2024",
                        "doi": "10.1109/JSTARS.2024.001",
                        "publication_title": "IEEE JSTARS",
                        "abstract": "Grid abstract.",
                        "accessType": "Open Access",
                        "citing_paper_count": "1,250",
                        "pdf_url": "https://ieeexplore.ieee.org/stamp/stamp.jsp?tp=&arnumber=6762843",
                    },
                    {
                        "article_number": "9990001",
                        "title": "IEEE Locked Paper",
                        "authors": None,
                        "publication_year": 2023,
                        "doi": "10.1109/LOCKED.2023.9",
                        "html_url": "https://ieeexplore.ieee.org/document/9990001/",
                        "access_type": "Locked",
                        "citing_paper_count": 7,
                    },
                    {
                        "article_number": "8880002",
                        "title": "IEEE Ephemera",
                        "access_type": "Ephemera",
                    },
                ]
            },
        )

    monkeypatch.setenv("IEEE_API_KEY", "ieee_test_key")
    ieee = get_provider("ieee_xplore")
    monkeypatch.setattr(ieee, "retry_delay", 0.0)

    async def run(lim: int):
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await ieee.search("smart grid", lim, client)

    papers = asyncio.run(run(500))
    assert calls == 2
    assert seen_params[0]["max_records"] == "200"
    assert len(papers) == 3
    assert papers[0].authors == ["Nikola Tesla"]
    assert papers[0].url == "https://ieeexplore.ieee.org/document/6762843"
    assert papers[0].open_access is True
    assert papers[0].citations == 1250
    assert papers[1].authors == []
    assert papers[1].url == "https://ieeexplore.ieee.org/document/9990001/"
    assert papers[1].open_access is False
    assert papers[1].citations == 7
    assert papers[2].open_access is True

    calls = 0
    seen_params.clear()
    asyncio.run(run(0))
    assert seen_params[0]["max_records"] == "1"


def test_google_scholar_hardening_num_clamp_resources_year_and_retry_429(monkeypatch) -> None:
    calls = 0
    seen_params: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        seen_params.append(dict(request.url.params))
        if calls == 1:
            return httpx.Response(429, headers={"Retry-After": "0"}, json={"error": "Rate limit"})
        return httpx.Response(
            200,
            json={
                "organic_results": [
                    {
                        "title": "Population biology of plants.",
                        "link": "https://www.cabdirect.org/abstract/1978",
                        "snippet": "The first chapter...",
                        "publication_info": {
                            "summary": "JL Harper - Population biology of plants., 1977 - cabdirect.org",
                            "authors": [{"name": "JL Harper"}, "bad_author"],
                        },
                        "resources": [
                            {"title": "nsysu.edu.tw", "file_format": "PDF", "link": "https://example.org/ch6.pdf"}
                        ],
                        "inline_links": {"cited_by": {"total": "1,420"}},
                    },
                    {
                        "title": "Scholar Edge Case",
                        "publication_info": None,
                        "resources": [{"title": "HTML", "file_format": "HTML", "link": "https://example.org/p"}],
                        "inline_links": None,
                    },
                ]
            },
        )

    monkeypatch.setenv("SERPAPI_API_KEY", "serp_test_key")
    gs = get_provider("google_scholar")
    monkeypatch.setattr(gs, "retry_delay", 0.0)

    async def run(lim: int):
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await gs.search("plant biology", lim, client)

    papers = asyncio.run(run(100))
    assert calls == 2
    assert seen_params[0]["num"] == "20"
    assert len(papers) == 2
    assert papers[0].authors == ["JL Harper"]
    assert papers[0].year == 1977
    assert papers[0].pdf_url == "https://example.org/ch6.pdf"
    assert papers[0].open_access is True
    assert papers[0].citations == 1420
    assert papers[1].authors == []
    assert papers[1].year is None
    assert papers[1].pdf_url is None
    assert papers[1].open_access is False
    assert papers[1].citations is None

    calls = 0
    seen_params.clear()
    asyncio.run(run(0))
    assert seen_params[0]["num"] == "1"


def test_wos_dual_mode_starter_expanded_query_guard_and_retry_429(monkeypatch) -> None:
    calls = 0
    seen_urls: list[str] = []
    seen_params: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        seen_urls.append(str(request.url).split("?")[0])
        seen_params.append(dict(request.url.params))
        if calls == 1:
            return httpx.Response(429, headers={"Retry-After": "0"}, json={"message": "Throttle"})
        if "/apis/wos-starter/" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "hits": [
                        {
                            "uid": "WOS:000999",
                            "title": "WoS Starter Trial Paper",
                            "source": {"sourceTitle": "Clarivate Journal", "publishYear": 2025},
                            "names": {"authors": [{"displayName": "Grace Hopper"}, "bad"]},
                            "identifiers": {"doi": "10.1000/wos.starter"},
                            "links": {"record": "https://www.webofscience.com/wos/woscc/full-record/WOS:000999"},
                            "citations": [{"db": "WOS", "count": 11}],
                        }
                    ]
                },
            )
        return httpx.Response(200, json={"Data": {"Records": {"records": {"REC": []}}}})

    monkeypatch.delenv("WOS_DATABASE_ID", raising=False)
    monkeypatch.setenv("WOS_API_KEY", "wos_key_test")
    monkeypatch.setenv("WOS_API_MODE", "expanded")
    wos = get_provider("web_of_science")
    monkeypatch.setattr(wos, "retry_delay", 0.0)

    async def run(q: str, lim: int):
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await wos.search(q, lim, client)

    asyncio.run(run("TI=(llm)", 500))
    assert calls == 2
    assert seen_urls[0] == "https://api.clarivate.com/api/wos"
    assert seen_params[0]["usrQuery"] == "TI=(llm)"
    assert seen_params[0]["count"] == "100"

    calls = 0
    seen_urls.clear()
    seen_params.clear()
    monkeypatch.setenv("WOS_API_MODE", "starter")
    papers = asyncio.run(run("retrieval augmented generation", 200))
    assert calls == 2
    assert seen_urls[0] == "https://api.clarivate.com/apis/wos-starter/v1/documents"
    assert seen_params[0]["q"] == "TS=(retrieval augmented generation)"
    assert seen_params[0]["limit"] == "50"
    assert seen_params[0]["db"] == "WOS"
    assert len(papers) == 1
    assert papers[0].authors == ["Grace Hopper"]
    assert papers[0].year == 2025
    assert papers[0].venue == "Clarivate Journal"
    assert papers[0].doi == "10.1000/wos.starter"
    assert papers[0].citations == 11


def test_datacite_hardening_identified_ua_clamp_abstract_container_pdf_and_429(monkeypatch) -> None:
    calls = 0
    seen_headers: list[dict[str, str]] = []
    seen_params: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        seen_headers.append(dict(request.headers))
        seen_params.append(dict(request.url.params))
        if calls == 1:
            return httpx.Response(429, headers={"Retry-After": "0"}, json={"errors": []})
        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "id": "10.48448/dc-1",
                        "attributes": {
                            "doi": "10.48448/dc-1",
                            "titles": [
                                {"title": "Subtitle First", "titleType": "Subtitle"},
                                {"title": "Primary <b>DataCite</b> Paper"},
                            ],
                            "creators": [{"givenName": "Ada", "familyName": "Lovelace"}],
                            "publicationYear": 2026,
                            "publisher": "Fallback Publisher",
                            "container": {"title": "ACL Proceedings"},
                            "descriptions": [
                                {"descriptionType": "SeriesInformation", "description": "Vol 1"},
                                {"descriptionType": "Abstract", "description": "<p>Clean <i>abstract</i> text.</p>"},
                            ],
                            "contentUrl": ["https://example.org/data.zip", "https://example.org/paper.pdf?dl=1"],
                            "rightsList": [{"rightsIdentifier": "CC-BY-4.0"}],
                            "citationCount": 9,
                        },
                    },
                    {
                        "id": "10.48448/dc-closed",
                        "attributes": {
                            "doi": "10.48448/dc-closed",
                            "titles": [{"title": "Embargoed Dataset"}],
                            "publisher": "Private Repo",
                            "rightsList": [{"rightsUri": "info:eu-repo/semantics/closedAccess"}],
                        },
                    },
                ]
            },
        )

    monkeypatch.setenv("CROSSREF_EMAIL", "scholar@univ.edu")
    dc = get_provider("datacite")
    monkeypatch.setattr(dc, "retry_delay", 0.0)

    async def run(lim: int):
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await dc.search("llm", lim, client)

    papers = asyncio.run(run(5000))
    assert calls == 2
    assert "scholar@univ.edu" in seen_headers[0]["user-agent"]
    assert seen_params[0]["page[size]"] == "1000"
    assert len(papers) == 2
    assert papers[0].title == "Primary DataCite Paper"
    assert papers[0].authors == ["Ada Lovelace"]
    assert papers[0].venue == "ACL Proceedings"
    assert papers[0].abstract == "Clean abstract text."
    assert papers[0].pdf_url == "https://example.org/paper.pdf?dl=1"
    assert papers[0].open_access is True
    assert papers[0].citations == 9
    assert papers[1].venue == "Private Repo"
    assert papers[1].open_access is False

    calls = 0
    seen_params.clear()
    asyncio.run(run(0))
    assert seen_params[0]["page[size]"] == "1"


def test_plos_hardening_doc_type_rows_clamp_pdf_url_clean_abstract_and_429(monkeypatch) -> None:
    calls = 0
    seen_params: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        seen_params.append(dict(request.url.params))
        if calls == 1:
            return httpx.Response(429, headers={"Retry-After": "0"}, text="Too Many Requests")
        return httpx.Response(
            200,
            json={
                "response": {
                    "docs": [
                        {
                            "id": "10.1371/journal.pone.0237749",
                            "title_display": "ML <i>Fuzzing</i> Survey",
                            "author_display": ["Yan Wang", " ", "Peng Jia"],
                            "publication_date": "2020-08-18T00:00:00Z",
                            "journal": "PLOS ONE",
                            "abstract": ["\n<p>Clean PLOS abstract.</p>\n"],
                        }
                    ]
                }
            },
        )

    plos = get_provider("plos")
    monkeypatch.setattr(plos, "retry_delay", 0.0)

    async def run(lim: int):
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await plos.search("machine learning", lim, client)

    papers = asyncio.run(run(500))
    assert calls == 2
    assert seen_params[0]["fq"] == "doc_type:full"
    assert seen_params[0]["rows"] == "100"
    assert len(papers) == 1
    assert papers[0].title == "ML Fuzzing Survey"
    assert papers[0].authors == ["Yan Wang", "Peng Jia"]
    assert papers[0].abstract == "Clean PLOS abstract."
    assert papers[0].url == "https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0237749"
    assert (
        papers[0].pdf_url
        == "https://journals.plos.org/plosone/article/file?id=10.1371/journal.pone.0237749&type=printable"
    )
    assert papers[0].open_access is True

    calls = 0
    seen_params.clear()
    asyncio.run(run(0))
    assert seen_params[0]["rows"] == "1"


def test_pmc_efetch_xml_parsing_retmax_clamp_and_429_retry(monkeypatch) -> None:
    calls = 0
    seen_esearch_params: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if request.url.path.endswith("esearch.fcgi"):
            seen_esearch_params.append(dict(request.url.params))
            if calls == 1:
                return httpx.Response(429, headers={"Retry-After": "0"}, text="Rate limited")
            return httpx.Response(200, json={"esearchresult": {"idlist": ["10680139"]}})
        return httpx.Response(
            200,
            text="""<?xml version="1.0" encoding="UTF-8"?>
<pmc-articleset>
  <article>
    <front>
      <journal-meta>
        <journal-title-group><journal-title>Hospital Pediatrics</journal-title></journal-title-group>
      </journal-meta>
      <article-meta>
        <article-id pub-id-type="pmcid">PMC10680139</article-id>
        <article-id pub-id-type="doi">10.1542/hpeds.2023-007258</article-id>
        <title-group><article-title>Human Factors Engineering</article-title></title-group>
        <contrib-group>
          <contrib contrib-type="author">
            <name><surname>Luo</surname><given-names>Brooke T.</given-names></name>
          </contrib>
          <contrib contrib-type="editor">
            <name><surname>Ignored</surname><given-names>Ed</given-names></name>
          </contrib>
        </contrib-group>
        <pub-date pub-type="ppub"><year>2023</year></pub-date>
        <abstract><title>ABSTRACT</title><p>Full PMC JATS abstract.</p></abstract>
      </article-meta>
    </front>
  </article>
</pmc-articleset>""",
        )

    pmc = get_provider("pmc")
    assert pmc.spec.mcp_template == "mcp/pubmed-mcp.json"
    monkeypatch.setattr(pmc, "retry_delay", 0.0)

    async def run(lim: int):
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await pmc.search("human factors", lim, client)

    papers = asyncio.run(run(5000))
    assert calls == 3
    assert seen_esearch_params[0]["retmax"] == "1000"
    assert len(papers) == 1
    assert papers[0].title == "Human Factors Engineering"
    assert papers[0].authors == ["Brooke T. Luo"]
    assert papers[0].year == 2023
    assert papers[0].venue == "Hospital Pediatrics"
    assert papers[0].doi == "10.1542/hpeds.2023-007258"
    assert papers[0].abstract == "Full PMC JATS abstract."
    assert papers[0].url == "https://pmc.ncbi.nlm.nih.gov/articles/PMC10680139/"
    assert papers[0].pdf_url == "https://pmc.ncbi.nlm.nih.gov/articles/PMC10680139/pdf/"
    assert papers[0].open_access is True

    calls = 0
    seen_esearch_params.clear()
    asyncio.run(run(0))
    assert seen_esearch_params[0]["retmax"] == "1"


def test_opencitations_direct_doi_lookup_token_header_and_429_retry(monkeypatch) -> None:
    from sitaka_research.providers import registry

    monkeypatch.delenv("OPENCITATIONS_ACCESS_TOKEN", raising=False)
    oc = get_provider("opencitations")
    assert oc.status() == "READY"

    monkeypatch.setenv("OPENCITATIONS_ACCESS_TOKEN", "oc_tok_123")
    monkeypatch.setattr(oc, "retry_delay", 0.0)

    seen_auths: list[str | None] = []
    cit_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal cit_calls
        seen_auths.append(request.headers.get("authorization"))
        url = str(request.url)
        if "/meta/v1/metadata/doi:10.1371/journal.pone.0237749" in url:
            return httpx.Response(
                200,
                json=[
                    {
                        "title": "Fuzzing ML Survey",
                        "author": "Wang, Yan [omid:ra/1]; Jia, Peng [orcid:0000-0001]",
                        "pub_date": "2020-08-18",
                        "venue": "Plos One [issn:1932-6203]",
                        "publisher": "PLoS [crossref:340]",
                    }
                ],
            )
        if "/index/v2/citation-count/doi:10.1371/journal.pone.0237749" in url:
            cit_calls += 1
            if cit_calls == 1:
                return httpx.Response(429, headers={"Retry-After": "0"}, text="Rate limited")
            return httpx.Response(200, json=[{"count": "61"}])
        return httpx.Response(404)

    orig_async_client = httpx.AsyncClient

    def mock_client(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return orig_async_client(*args, **kwargs)

    monkeypatch.setattr(registry.httpx, "AsyncClient", mock_client)
    papers, results = asyncio.run(
        registry.search_all(
            "https://doi.org/10.1371/journal.pone.0237749",
            limit_per_provider=1,
            provider_ids=["opencitations"],
        )
    )
    assert cit_calls == 2
    assert all(a == "oc_tok_123" for a in seen_auths)
    assert len(papers) == 1
    assert papers[0].title == "Fuzzing ML Survey"
    assert papers[0].authors == ["Wang, Yan", "Jia, Peng"]
    assert papers[0].year == 2020
    assert papers[0].venue == "Plos One"
    assert papers[0].doi == "10.1371/journal.pone.0237749"
    assert papers[0].citations == 61
    assert results[0].status == "ok"


def test_deduplicate_papers_transitive_merge_ids_and_year_guard() -> None:
    p_oa = PaperRecord(
        title="Clinical Trial: Ginkgo-Warfarin",
        provider="openalex",
        year=2023,
        doi="https://doi.org/10.1000/gw.1",
        citations=14,
    )
    p_pm = PaperRecord(
        title="Clinical Trial Ginkgo Warfarin",
        provider="pubmed",
        year=2023,
        doi="10.1000/GW.1",
        pmid="98765432",
        abstract="Detailed biomedical abstract from PubMed.",
        is_retracted=True,
    )
    p_epmc = PaperRecord(
        title="Slightly Different Title Without DOI",
        provider="europe_pmc",
        year=2023,
        pmid="98765432",
        pmcid="PMC7654321",
        pdf_url="https://europepmc.org/articles/PMC7654321?pdf=render",
        open_access=True,
        citations=22,
    )
    # Same title but published 5 years later -> distinct record
    p_later = PaperRecord(
        title="Clinical Trial: Ginkgo-Warfarin",
        provider="crossref",
        year=2028,
    )
    # arXiv version-insensitive match
    p_ax1 = PaperRecord(title="Transformer Paper", provider="arxiv", year=2017, arxiv_id="1706.03762v1")
    p_ax2 = PaperRecord(title="Transformer Paper Updated", provider="semantic_scholar", year=2017, arxiv_id="1706.03762v7", citations=50000)

    unique = deduplicate_papers([p_oa, p_pm, p_epmc, p_later, p_ax1, p_ax2])
    assert len(unique) == 3

    merged_gw = unique[0]
    assert merged_gw.provider == "openalex"
    assert merged_gw.sources == ["openalex", "pubmed", "europe_pmc"]
    assert merged_gw.normalized_pmid() == "98765432"
    assert merged_gw.normalized_pmcid() == "PMC7654321"
    assert merged_gw.citations == 22
    assert merged_gw.open_access is True
    assert merged_gw.is_retracted is True
    assert merged_gw.abstract == "Detailed biomedical abstract from PubMed."
    # Original object not mutated
    assert p_oa.sources == ["openalex"]
    assert p_oa.is_retracted is None

    assert unique[1].year == 2028
    assert unique[1].provider == "crossref"

    merged_ax = unique[2]
    assert merged_ax.normalized_arxiv_id() == "1706.03762"
    assert merged_ax.citations == 50000
    assert merged_ax.sources == ["arxiv", "semantic_scholar"]


def test_safe_search_captures_timing_http_status_and_error_type() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="Service Unavailable")

    provider = get_provider("arxiv")
    provider.max_retries = 0  # type: ignore[attr-defined]
    provider.delay_seconds = 0.0  # type: ignore[attr-defined]
    try:
        async def _run():
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                return await provider.safe_search("llm", limit=1, client=client)

        res = asyncio.run(_run())
    finally:
        provider.max_retries = 2  # type: ignore[attr-defined]
        provider.delay_seconds = 3.0  # type: ignore[attr-defined]

    assert res.status == "error"
    assert res.http_status == 503
    assert res.error_type == "HTTPStatusError"
    assert res.elapsed_ms is not None and res.elapsed_ms >= 0.0
    summary = res.to_summary_dict()
    assert summary["http_status"] == 503
    assert summary["error_type"] == "HTTPStatusError"
    assert "elapsed_ms" in summary


def test_core_providers_populate_extended_scholarly_fields(monkeypatch) -> None:
    from sitaka_research.providers import registry

    monkeypatch.setenv("UNPAYWALL_EMAIL", "test@uni.edu")

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "api.openalex.org" in url:
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "id": "https://openalex.org/W1",
                            "display_name": "Shared Rich Study",
                            "publication_year": 2024,
                            "doi": "https://doi.org/10.1000/rich.1",
                            "type": "article",
                            "is_retracted": True,
                            "cited_by_count": 30,
                            "ids": {
                                "pmid": "https://pubmed.ncbi.nlm.nih.gov/33445566",
                                "pmcid": "https://www.ncbi.nlm.nih.gov/pmc/articles/PMC887766",
                            },
                            "biblio": {"volume": "15", "issue": "2", "first_page": "40", "last_page": "52"},
                            "open_access": {"is_oa": False, "oa_url": None},
                            "primary_location": {
                                "source": {"display_name": "Rich Journal", "host_organization_name": "Rich Pub"}
                            },
                            "authorships": [{"author": {"display_name": "Ada Lovelace"}}],
                        }
                    ]
                },
            )
        if "api.unpaywall.org" in url:
            return httpx.Response(
                200,
                json={
                    "doi": "10.1000/rich.1",
                    "is_oa": True,
                    "best_oa_location": {"url_for_pdf": "https://oa.example.org/rich.pdf"},
                },
            )
        return httpx.Response(404)

    orig_async_client = httpx.AsyncClient

    def mock_client(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return orig_async_client(*args, **kwargs)

    monkeypatch.setattr(registry.httpx, "AsyncClient", mock_client)
    papers, results = asyncio.run(
        registry.search_all("rich study", limit_per_provider=1, provider_ids=["openalex", "unpaywall"])
    )
    assert len(papers) == 1
    p = papers[0]
    assert p.normalized_pmid() == "33445566"
    assert p.normalized_pmcid() == "PMC887766"
    assert p.volume == "15"
    assert p.issue == "2"
    assert p.pages == "40-52"
    assert p.publisher == "Rich Pub"
    assert p.publication_type == "article"
    assert p.is_retracted is True
    assert p.pdf_url == "https://oa.example.org/rich.pdf"
    assert p.open_access is True
    assert p.sources == ["openalex", "unpaywall"]
    assert all(r.elapsed_ms is not None for r in results)


def test_cli_search_compact_json_and_retracted_text_output(monkeypatch, capsys) -> None:
    from sitaka_research.models import ProviderSearchResult

    sample_paper = PaperRecord(
        title="Retracted Multi-Source Paper",
        provider="openalex",
        year=2024,
        doi="10.1000/ret.1",
        pmid="112233",
        is_retracted=True,
        sources=["openalex", "crossref"],
    )
    sample_res = ProviderSearchResult(provider_id="openalex", status="ok", papers=[sample_paper], elapsed_ms=15.0)

    async def fake_search_all(**kwargs):
        return [sample_paper], [sample_res]

    monkeypatch.setattr(cli, "search_all", fake_search_all)

    assert cli.main(["search", "retracted", "--json", "--compact"]) == 0
    out_json = json.loads(capsys.readouterr().out)
    assert out_json["papers"][0]["pmid"] == "112233"
    assert out_json["papers"][0]["is_retracted"] is True
    assert "arxiv_id" not in out_json["papers"][0]
    assert out_json["provider_summary"][0]["elapsed_ms"] == 15.0

    from rich.console import Console

    buf = io.StringIO()
    monkeypatch.setattr(cli, "console", Console(file=buf, force_terminal=False, width=200))
    assert cli.main(["search", "retracted"]) == 0
    out_text = buf.getvalue()
    assert "[openalex+crossref]" in out_text
    assert "[RETRACTED]" in out_text


def test_remaining_core_providers_extended_fields() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "api.crossref.org" in url:
            return httpx.Response(
                200,
                json={
                    "message": {
                        "items": [
                            {
                                "title": ["Crossref Retracted Work"],
                                "DOI": "10.1000/cr.ret",
                                "volume": "9",
                                "issue": "4",
                                "page": "12-19",
                                "publisher": "Crossref Pub",
                                "type": "journal-article",
                                "relation": {"is-retracted-by": [{"id": "10.1000/ret.notice"}]},
                            }
                        ]
                    }
                },
            )
        if "export.arxiv.org" in url:
            return httpx.Response(
                200,
                text="""<?xml version="1.0" encoding="UTF-8"?>
                <feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
                  <entry>
                    <id>http://arxiv.org/abs/2401.12345v3</id>
                    <title>Arxiv Preprint</title>
                    <summary>Preprint summary.</summary>
                    <published>2024-01-15T00:00:00Z</published>
                    <author><name>Grace Hopper</name></author>
                  </entry>
                </feed>""",
            )
        if "europepmc" in url:
            return httpx.Response(
                200,
                json={
                    "resultList": {
                        "result": [
                            {
                                "title": "EPMC Retracted",
                                "source": "MED",
                                "id": "556677",
                                "pmid": "556677",
                                "pmcid": "PMC443322",
                                "pubYear": "2022",
                                "journalVolume": "44",
                                "issue": "1",
                                "pageInfo": "e100",
                                "pubType": "research-article",
                                "isRetracted": "Y",
                            }
                        ]
                    }
                },
            )
        if "esearch.fcgi" in url and "db=pubmed" in url:
            return httpx.Response(200, json={"esearchresult": {"idlist": ["778899"]}})
        if "efetch.fcgi" in url and "db=pubmed" in url:
            return httpx.Response(
                200,
                text="""<PubmedArticleSet><PubmedArticle>
                  <MedlineCitation>
                    <PMID>778899</PMID>
                    <Article>
                      <Journal><JournalIssue><Volume>8</Volume><Issue>2</Issue><PubDate><Year>2021</Year></PubDate></JournalIssue><Title>PM J</Title></Journal>
                      <ArticleTitle>PubMed Retracted Study</ArticleTitle>
                      <Pagination><MedlinePgn>50-60</MedlinePgn></Pagination>
                      <PublicationTypeList><PublicationType>Journal Article</PublicationType><PublicationType>Retracted Publication</PublicationType></PublicationTypeList>
                    </Article>
                  </MedlineCitation>
                  <PubmedData><ArticleIdList><ArticleId IdType="pmc">PMC778899</ArticleId></ArticleIdList></PubmedData>
                </PubmedArticle></PubmedArticleSet>""",
            )
        if "esearch.fcgi" in url and "db=pmc" in url:
            return httpx.Response(200, json={"esearchresult": {"idlist": ["900111"]}})
        if "efetch.fcgi" in url and "db=pmc" in url:
            return httpx.Response(
                200,
                text="""<pmc-articleset><article article-type="research-article">
                  <front>
                    <journal-meta><journal-title-group><journal-title>PMC J</journal-title></journal-title-group><publisher><publisher-name>PMC Press</publisher-name></publisher></journal-meta>
                    <article-meta>
                      <article-id pub-id-type="pmc">900111</article-id>
                      <article-id pub-id-type="pmid">110099</article-id>
                      <title-group><article-title>PMC Open Study</article-title></title-group>
                      <volume>3</volume><issue>1</issue><fpage>1</fpage><lpage>15</lpage>
                    </article-meta>
                  </front>
                </article></pmc-articleset>""",
            )
        if "api.semanticscholar.org" in url:
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "title": "S2 Rich Paper",
                            "year": 2024,
                            "externalIds": {"DOI": "10.1000/s2.rich", "PubMed": "665544", "PubMedCentral": "PMC665544", "ArXiv": "2402.00001"},
                            "journal": {"name": "S2 Journal", "volume": "20", "pages": "300-312"},
                            "publicationTypes": ["JournalArticle"],
                            "citationCount": 42,
                        }
                    ]
                },
            )
        return httpx.Response(404)

    async def _run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            cr = await get_provider("crossref").search("q", 1, client)
            ax_prov = get_provider("arxiv")
            ax_prov.delay_seconds = 0.0  # type: ignore[attr-defined]
            try:
                ax = await ax_prov.search("q", 1, client)
            finally:
                ax_prov.delay_seconds = 3.0  # type: ignore[attr-defined]
            epmc = await get_provider("europe_pmc").search("q", 1, client)
            pm = await get_provider("pubmed").search("q", 1, client)
            pmc = await get_provider("pmc").search("q", 1, client)
            s2 = await get_provider("semantic_scholar").search("q", 1, client)
            return cr[0], ax[0], epmc[0], pm[0], pmc[0], s2[0]

    cr, ax, epmc, pm, pmc, s2 = asyncio.run(_run())

    assert (cr.volume, cr.issue, cr.pages, cr.publisher, cr.publication_type, cr.is_retracted) == (
        "9",
        "4",
        "12-19",
        "Crossref Pub",
        "journal-article",
        True,
    )
    assert ax.normalized_arxiv_id() == "2401.12345"
    assert ax.normalized_arxiv_id(strip_version=False) == "2401.12345v3"
    assert ax.publication_type == "preprint"

    assert (epmc.normalized_pmid(), epmc.normalized_pmcid(), epmc.volume, epmc.issue, epmc.pages, epmc.is_retracted) == (
        "556677",
        "PMC443322",
        "44",
        "1",
        "e100",
        True,
    )
    assert (pm.normalized_pmid(), pm.normalized_pmcid(), pm.volume, pm.issue, pm.pages, pm.is_retracted) == (
        "778899",
        "PMC778899",
        "8",
        "2",
        "50-60",
        True,
    )
    assert (pmc.normalized_pmid(), pmc.normalized_pmcid(), pmc.volume, pmc.issue, pmc.pages, pmc.publisher) == (
        "110099",
        "PMC900111",
        "3",
        "1",
        "1-15",
        "PMC Press",
    )
    assert (s2.normalized_pmid(), s2.normalized_pmcid(), s2.normalized_arxiv_id(), s2.volume, s2.pages, s2.publication_type) == (
        "665544",
        "PMC665544",
        "2402.00001",
        "20",
        "300-312",
        "JournalArticle",
    )












