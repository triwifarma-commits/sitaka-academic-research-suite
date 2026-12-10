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

    def handler(request: httpx.Request) -> httpx.Response:
        seen_params.append(dict(request.url.params))
        if request.url.path.endswith("esearch.fcgi"):
            return httpx.Response(200, json={"esearchresult": {"idlist": ["12345"]}})
        return httpx.Response(
            200,
            json={
                "result": {
                    "12345": {
                        "title": "PubMed Free Test",
                        "authors": [{"name": "Doe J"}],
                        "pubdate": "2025 Jan",
                        "articleids": [{"idtype": "doi", "value": "10.1000/pm"}],
                        "fulljournalname": "J Med Test",
                    }
                }
            },
        )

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
    assert urls_called == ["https://api.core.ac.uk/v3/search/works"]


def test_core_keyed_tier_requires_key_and_runs_with_key(monkeypatch) -> None:
    auth_headers: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        auth_headers.append(request.headers.get("authorization", ""))
        return httpx.Response(200, json={"results": [{"title": "CORE Keyed Paper", "yearPublished": 2024}]})

    monkeypatch.delenv("CORE_API_KEY", raising=False)
    core = get_provider("core")
    assert core.spec.tier == "free_key"
    assert not core.is_configured()
    assert core.status() == "NEEDS_API_KEY"

    monkeypatch.setenv("CORE_API_KEY", "core_test_key")
    assert core.is_configured()
    assert core.status() == "READY"

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await core.search("open access", 2, client)

    papers = asyncio.run(run())
    assert len(papers) == 1
    assert papers[0].title == "CORE Keyed Paper"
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

    def handler(request: httpx.Request) -> httpx.Response:
        urls_called.append(str(request.url).split("?")[0])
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
                        }
                    ]
                }
            },
        )

    monkeypatch.setenv("NASA_ADS_API_KEY", "ads_secret")
    monkeypatch.delenv("NASA_ADS_BASE_URL", raising=False)
    ads = get_provider("nasa_ads")

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await ads.search("cosmology", 2, client)

    papers = asyncio.run(run())
    assert urls_called == ["https://api.scixplorer.org/v1/search/query"]
    assert papers[0].url == "https://scixplorer.org/abs/2025ApJ...1..1D/abstract"

    urls_called.clear()
    monkeypatch.setenv("NASA_ADS_BASE_URL", "adsabs")
    papers = asyncio.run(run())
    assert urls_called == ["https://api.adsabs.harvard.edu/v1/search/query"]
    assert papers[0].url == "https://ui.adsabs.harvard.edu/abs/2025ApJ...1..1D/abstract"


def test_scopus_high_citations_and_empty_result_entry(monkeypatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "search-results": {
                    "entry": [
                        {"error": "Result set was empty"},
                        {
                            "dc:title": "Landmark Paper",
                            "dc:creator": "Vaswani A.",
                            "prism:coverDate": "2017-06-12",
                            "prism:doi": "10.5555/landmark",
                            "prism:publicationName": "NeurIPS",
                            "prism:url": "https://api.elsevier.com/1",
                            "citedby-count": "123456",
                        },
                    ]
                }
            },
        )

    monkeypatch.setenv("SCOPUS_API_KEY", "scopus_key_123")
    scopus = get_provider("scopus")

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await scopus.search("attention", 5, client)

    papers = asyncio.run(run())
    assert len(papers) == 1
    assert papers[0].title == "Landmark Paper"
    assert papers[0].citations == 123456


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
                "response": {
                    "results": {
                        "result": {
                            "metadata": {
                                "oaf:entity": {
                                    "oaf:result": {
                                        "title": [{"$": "OpenAIRE Single Dict Result"}],
                                        "creator": "Single Author",
                                        "dateofacceptance": None,
                                    }
                                }
                            }
                        }
                    }
                }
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
    assert oa_papers[0].title == "OpenAIRE Single Dict Result"
    assert oa_papers[0].authors == ["Single Author"]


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
    def pubmed_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("esearch.fcgi"):
            return httpx.Response(200, json={"esearchresult": {"idlist": ["999"]}})
        return httpx.Response(
            200,
            json={
                "result": {
                    "999": {
                        "title": "Null Arrays Paper",
                        "authors": None,
                        "articleids": None,
                        "pubdate": None,
                    }
                }
            },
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
        async with httpx.AsyncClient(transport=httpx.MockTransport(pubmed_handler)) as c1:
            pm = await get_provider("pubmed").search("x", 2, c1)
        async with httpx.AsyncClient(transport=httpx.MockTransport(doaj_handler)) as c2:
            dj = await get_provider("doaj").search("x", 2, c2)
        return pm, dj

    pm, dj = asyncio.run(run())
    assert pm[0].title == "Null Arrays Paper"
    assert pm[0].authors == []
    assert dj[0].title == "DOAJ Nulls"
    assert dj[0].authors == []


def test_access_model_and_institutional_email_metadata() -> None:
    ieee = get_provider("ieee_xplore").spec
    s2 = get_provider("semantic_scholar").spec
    springer = get_provider("springer_nature").spec
    assert ieee.access_model == "institutional_email_key"
    assert ieee.requires_institutional_email is True
    assert s2.access_model == "free_no_key"
    assert s2.requires_institutional_email is True
    assert springer.access_model == "freemium_key"
    assert "openaccess" in springer.paid_branches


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

    monkeypatch.setenv("UNPAYWALL_EMAIL", "researcher@example.org")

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
        if "esummary.fcgi" in url:
            return httpx.Response(
                200,
                json={
                    "result": {
                        "9991": {
                            "title": "PMC OA Paper",
                            "authors": [{"name": "Lee K"}],
                            "pubdate": "2024",
                            "articleids": [{"idtype": "doi", "value": "10.1000/pmc-1"}],
                            "fulljournalname": "BMC Bio",
                        }
                    }
                },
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
