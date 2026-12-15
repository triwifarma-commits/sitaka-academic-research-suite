"""Unit tests for modular provider hardening: shared retries, timeouts, loop-safe locks, enrichers, shims, and resolver retries."""

from __future__ import annotations

import asyncio
import datetime
from email.utils import format_datetime

import httpx
import pytest

from sitaka_research import resolver
from sitaka_research.config import PROVIDER_SPECS_BY_ID, redact_secrets, resolve_nasa_ads_base_url
from sitaka_research.models import PaperRecord
from sitaka_research.providers import (
    BaseProvider,
    Phase2Enricher,
    ProviderBlockedError,
    free_providers,
    keyed_providers,
)
from sitaka_research.providers.enrichers import OpenCitationsProvider, UnpaywallProvider
from sitaka_research.providers.general import CrossrefProvider
from sitaka_research.providers.http import LoopBoundLock, parse_retry_after, request_with_retry
from sitaka_research.providers.parsing import (
    as_list,
    clamp_limit,
    clean_html,
    first_str,
    format_page_range,
    safe_count,
    safe_year,
)
from sitaka_research.providers.preprints import ArxivProvider
from sitaka_research.providers.registry import PROVIDERS, get_provider
from sitaka_research.providers.repositories import OpenAIREProvider


def test_parse_retry_after_seconds_and_http_date() -> None:
    assert parse_retry_after(None) is None
    assert parse_retry_after("") is None
    assert parse_retry_after("not-a-date") is None
    assert parse_retry_after("0") == 0.0
    assert parse_retry_after("2.5") == 2.5
    assert parse_retry_after("-3") == 0.0

    future_dt = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=5)
    parsed_future = parse_retry_after(format_datetime(future_dt, usegmt=True))
    assert parsed_future is not None
    assert 0.0 <= parsed_future <= 6.5

    past_dt = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=30)
    assert parse_retry_after(format_datetime(past_dt, usegmt=True)) == 0.0


def test_request_with_retry_handles_429_503_transient_errors_and_allow_statuses() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        path = request.url.path
        if path == "/transient":
            if calls == 1:
                raise httpx.ConnectError("transient reset", request=request)
            if calls == 2:
                return httpx.Response(503, headers={"Retry-After": "0"}, text="busy")
            return httpx.Response(200, json={"ok": True})
        if path == "/not-found":
            return httpx.Response(404, text="missing")
        if path == "/bad-request":
            return httpx.Response(400, text="bad")
        return httpx.Response(200)

    async def run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            resp = await request_with_retry(
                client,
                "https://example.test/transient",
                max_retries=2,
                retry_delay=0.0,
            )
            assert resp.status_code == 200
            assert calls == 3

            not_found = await request_with_retry(
                client,
                "https://example.test/not-found",
                max_retries=2,
                retry_delay=0.0,
                allow_statuses=(404,),
            )
            assert not_found.status_code == 404
            assert calls == 4

            with pytest.raises(httpx.HTTPStatusError):
                await request_with_retry(
                    client,
                    "https://example.test/bad-request",
                    max_retries=2,
                    retry_delay=0.0,
                )
            assert calls == 5  # 400 is not retried

    asyncio.run(run())


def test_loop_bound_lock_survives_multiple_event_loops() -> None:
    lock = LoopBoundLock()
    acquired_loops: list[int] = []

    async def acquire_once() -> None:
        async with lock:
            acquired_loops.append(id(asyncio.get_running_loop()))

    asyncio.run(acquire_once())
    asyncio.run(acquire_once())
    assert len(acquired_loops) == 2


def test_arxiv_concurrent_calls_serialize_and_survive_multiple_loops() -> None:
    in_flight = 0
    max_in_flight = 0
    atom_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<feed xmlns="http://www.w3.org/2005/Atom">'
        "<entry><id>https://arxiv.org/abs/2401.00001v1</id>"
        "<title>Lock Safe arXiv</title><summary>Abstract</summary>"
        "<published>2024-01-01T00:00:00Z</published>"
        "<author><name>Ada Lovelace</name></author></entry></feed>"
    )

    class SlowTransport(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            nonlocal in_flight, max_in_flight
            in_flight += 1
            max_in_flight = max(max_in_flight, in_flight)
            await asyncio.sleep(0.02)
            in_flight -= 1
            return httpx.Response(200, text=atom_xml)

    arxiv = ArxivProvider(PROVIDER_SPECS_BY_ID["arxiv"])
    arxiv.delay_seconds = 0.0

    async def run_batch() -> None:
        async with httpx.AsyncClient(transport=SlowTransport()) as client:
            res_a, res_b = await asyncio.gather(
                arxiv.search("quantum", 1, client),
                arxiv.search("photonics", 1, client),
            )
            assert len(res_a) == 1
            assert len(res_b) == 1

    asyncio.run(run_batch())
    asyncio.run(run_batch())
    assert max_in_flight == 1


def test_openaire_concurrent_token_exchange_deduplicates_oidc_post(monkeypatch) -> None:
    token_posts = 0

    class AsyncMockTransport(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            nonlocal token_posts
            url = str(request.url)
            if "openid-connect/token" in url:
                token_posts += 1
                await asyncio.sleep(0.02)
                return httpx.Response(200, json={"access_token": "single_tok", "expires_in": 3600})
            assert request.headers.get("authorization") == "Bearer single_tok"
            return httpx.Response(200, json={"results": [{"mainTitle": "OpenAIRE Concurrency"}]})

    monkeypatch.setenv("OPENAIRE_CLIENT_ID", "cid")
    monkeypatch.setenv("OPENAIRE_CLIENT_SECRET", "csec")
    monkeypatch.delenv("OPENAIRE_REFRESH_TOKEN", raising=False)
    monkeypatch.delenv("OPENAIRE_ACCESS_TOKEN", raising=False)

    provider = OpenAIREProvider(PROVIDER_SPECS_BY_ID["openaire"])

    async def run() -> None:
        async with httpx.AsyncClient(transport=AsyncMockTransport()) as client:
            a, b, c = await asyncio.gather(
                provider.search("open science", 1, client),
                provider.search("open data", 1, client),
                provider.search("open access", 1, client),
            )
            assert len(a) == len(b) == len(c) == 1

    asyncio.run(run())
    assert token_posts == 1


def test_per_provider_timeouts_enforced_on_shared_client() -> None:
    seen_timeouts: dict[str, float | None] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        timeout_ext = request.extensions.get("timeout") or {}
        host = request.url.host
        seen_timeouts[host] = timeout_ext.get("read")
        if "ebi.ac.uk" in host:
            return httpx.Response(200, json={"resultList": {"result": []}})
        if "datacite.org" in host:
            return httpx.Response(200, json={"data": []})
        if "openalex.org" in host:
            return httpx.Response(200, json={"results": []})
        return httpx.Response(200, json={})

    epmc = get_provider("europe_pmc")
    dc = get_provider("datacite")
    oa = get_provider("openalex")

    async def run() -> None:
        async with httpx.AsyncClient(timeout=5.0, transport=httpx.MockTransport(handler)) as client:
            await asyncio.gather(
                epmc.search("test", 1, client),
                dc.search("test", 1, client),
                oa.search("test", 1, client),
            )

    asyncio.run(run())
    assert seen_timeouts["www.ebi.ac.uk"] == 45.0
    assert seen_timeouts["api.datacite.org"] == 30.0
    assert seen_timeouts["api.openalex.org"] == 20.0


def test_phase2_enricher_semaphore_bounds_concurrency(monkeypatch) -> None:
    monkeypatch.setenv("UNPAYWALL_EMAIL", "scholar@univ.edu")
    in_flight = 0
    max_in_flight = 0

    class CountingTransport(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            nonlocal in_flight, max_in_flight
            in_flight += 1
            max_in_flight = max(max_in_flight, in_flight)
            await asyncio.sleep(0.02)
            in_flight -= 1
            return httpx.Response(
                200,
                json={"is_oa": True, "best_oa_location": {"url_for_pdf": "https://oa.test/paper.pdf"}},
            )

    enricher = UnpaywallProvider(PROVIDER_SPECS_BY_ID["unpaywall"])
    enricher.enrichment_concurrency = 2
    enricher.max_enrichment_targets = 6
    papers = [
        PaperRecord(title=f"Paper {i}", provider="openalex", doi=f"10.1000/test.{i}")
        for i in range(6)
    ]

    async def run() -> None:
        async with httpx.AsyncClient(transport=CountingTransport()) as client:
            res = await enricher.enrich_papers(papers, client)
            assert res.status == "ok"
            assert "6/6" in res.message

    asyncio.run(run())
    assert max_in_flight <= 2
    assert all(p.pdf_url == "https://oa.test/paper.pdf" for p in papers)
    assert all("unpaywall" in p.sources for p in papers)


def test_polymorphic_status_and_enricher_hierarchy(monkeypatch) -> None:
    assert isinstance(get_provider("unpaywall"), Phase2Enricher)
    assert isinstance(get_provider("opencitations"), Phase2Enricher)
    assert not isinstance(get_provider("openalex"), Phase2Enricher)
    assert all(isinstance(p, BaseProvider) for p in PROVIDERS.values())

    cr = CrossrefProvider(PROVIDER_SPECS_BY_ID["crossref"])
    monkeypatch.setenv("CROSSREF_MODE", "plus")
    monkeypatch.delenv("CROSSREF_PLUS_API_KEY", raising=False)
    assert cr.status() == "NEEDS_API_KEY"
    assert cr.is_configured() is False

    monkeypatch.setenv("CROSSREF_PLUS_API_KEY", "cr_plus_tok")
    assert cr.status() == "READY"
    assert cr.is_configured() is True


def test_legacy_compatibility_shims_reexport_all_providers_and_parsers() -> None:
    assert free_providers.OpenAlexProvider is type(get_provider("openalex"))
    assert free_providers.UnpaywallProvider is UnpaywallProvider
    assert free_providers.OpenCitationsProvider is OpenCitationsProvider
    assert callable(free_providers.parse_openalex_work)
    assert callable(free_providers.parse_crossref_work)
    assert callable(free_providers._parse_pmc_article)
    assert callable(free_providers._pick_oa_pdf)

    assert keyed_providers.SemanticScholarProvider is type(get_provider("semantic_scholar"))
    assert keyed_providers.PubMedProvider is type(get_provider("pubmed"))
    assert callable(keyed_providers._parse_pubmed_article)
    assert callable(keyed_providers.parse_pubmed_article)


def test_resolver_verify_doi_recovers_from_transient_429(monkeypatch) -> None:
    monkeypatch.delenv("UNPAYWALL_EMAIL", raising=False)
    monkeypatch.setattr(resolver, "_RESOLVER_RETRY_DELAY", 0.0)
    cr_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal cr_calls
        url = str(request.url)
        if "api.crossref.org/works/" in url:
            cr_calls += 1
            if cr_calls == 1:
                return httpx.Response(429, headers={"Retry-After": "0"}, text="rate limited")
            return httpx.Response(
                200,
                json={
                    "message": {
                        "DOI": "10.1000/retry.1",
                        "title": ["Retry Hardened Study"],
                        "author": [{"given": "Grace", "family": "Hopper"}],
                        "issued": {"date-parts": [[2024]]},
                        "container-title": ["Journal of Reliable Systems"],
                    }
                },
            )
        return httpx.Response(404)

    async def run() -> dict:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await resolver.verify_doi("10.1000/retry.1", client=client)

    card = asyncio.run(run())
    assert cr_calls == 2
    assert card["status"] == "VERIFIED"
    assert card["paper"]["title"] == "Retry Hardened Study"


def test_parsing_helpers_handle_edge_cases() -> None:
    assert safe_year("2024-05-01") == 2024
    assert safe_year(2023) == 2023
    assert safe_year(True) is None
    assert safe_year("bad") is None

    assert safe_count("1,234") == 1234
    assert safe_count(42) == 42
    assert safe_count(False) is None
    assert safe_count("  ") is None
    assert safe_count("n/a") is None

    assert clean_html("<p>Hello &amp; <b>world</b></p>") == "Hello & world"
    assert clean_html("   ") is None
    assert clean_html(None) is None

    assert first_str(["", "  first  ", "second"]) == "first"
    assert first_str("  solo ") == "solo"
    assert first_str([]) is None

    assert as_list(None) == []
    assert as_list("x") == ["x"]
    assert as_list([1, 2]) == [1, 2]

    assert format_page_range("10", "20") == "10-20"
    assert format_page_range("10", "10") == "10"
    assert format_page_range(None, None, "e123") == "e123"
    assert format_page_range(None, None, "") is None

    assert clamp_limit(0, 50) == 1
    assert clamp_limit(200, 50) == 50
    assert clamp_limit(10, 50) == 10


def test_safe_search_maps_provider_blocked_error_to_blocked_status() -> None:
    class BlockedProvider(BaseProvider):
        async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
            raise ProviderBlockedError("Anubis PoW challenge", http_status=202)

    provider = BlockedProvider(PROVIDER_SPECS_BY_ID["dblp"])

    async def run() -> object:
        async with httpx.AsyncClient() as client:
            return await provider.safe_search("graph", limit=5, client=client)

    res = asyncio.run(run())
    assert res.status == "blocked"
    assert res.http_status == 202
    assert res.error_type == "ProviderBlockedError"
    assert "Anubis" in res.message


def test_arxiv_recovers_from_transient_error_without_holding_lock() -> None:
    calls = 0
    atom_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<feed xmlns="http://www.w3.org/2005/Atom">'
        "<entry><id>https://arxiv.org/abs/2402.00001v1</id>"
        "<title>Transient Recovery</title><summary>Ok</summary>"
        "<published>2024-02-01T00:00:00Z</published>"
        "<author><name>Alan Turing</name></author></entry></feed>"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise httpx.ConnectError("reset", request=request)
        return httpx.Response(200, text=atom_xml)

    arxiv = ArxivProvider(PROVIDER_SPECS_BY_ID["arxiv"])
    arxiv.delay_seconds = 0.0
    arxiv.max_retries = 1

    async def run() -> list[PaperRecord]:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await arxiv.search("turing", 1, client)

    papers = asyncio.run(run())
    assert calls == 2
    assert len(papers) == 1
    assert papers[0].title == "Transient Recovery"


def test_openaire_oidc_token_exchange_retries_transient_503(monkeypatch) -> None:
    token_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal token_calls
        url = str(request.url)
        if "openid-connect/token" in url:
            token_calls += 1
            if token_calls == 1:
                return httpx.Response(503, headers={"Retry-After": "0"}, text="busy")
            return httpx.Response(200, json={"access_token": "retried_tok", "expires_in": 3600})
        assert request.headers.get("authorization") == "Bearer retried_tok"
        return httpx.Response(200, json={"results": [{"mainTitle": "OpenAIRE Retried"}]})

    monkeypatch.setenv("OPENAIRE_CLIENT_ID", "cid")
    monkeypatch.setenv("OPENAIRE_CLIENT_SECRET", "csec")
    monkeypatch.delenv("OPENAIRE_REFRESH_TOKEN", raising=False)
    monkeypatch.delenv("OPENAIRE_ACCESS_TOKEN", raising=False)

    provider = OpenAIREProvider(PROVIDER_SPECS_BY_ID["openaire"])

    async def run() -> list[PaperRecord]:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await provider.search("open science", 1, client)

    papers = asyncio.run(run())
    assert token_calls == 2
    assert len(papers) == 1
    assert papers[0].title == "OpenAIRE Retried"


def test_shim_all_exports_resolve_cleanly() -> None:
    for sym in free_providers.__all__:
        assert hasattr(free_providers, sym), f"Missing free_providers export: {sym}"
    for sym in keyed_providers.__all__:
        assert hasattr(keyed_providers, sym), f"Missing keyed_providers export: {sym}"


def test_redact_secrets_query_params_serpapi_and_encoded_env_secrets(monkeypatch) -> None:
    import urllib.parse

    secret_val = "tok/with spaces+special=1"
    monkeypatch.setenv("SPRINGER_API_KEY", secret_val)

    url = (
        "https://api.example.org/v1/search"
        "?q=transformers&api_key=ak_123&apikey=ak_456&refreshToken=rt_789"
        "&email=alice@univ.edu&mailto=bob@univ.edu&rows=10&db=pubmed"
    )
    redacted_url = redact_secrets(url)
    for leaked in ("ak_123", "ak_456", "rt_789", "alice@univ.edu", "bob@univ.edu"):
        assert leaked not in redacted_url
    for expected in (
        "https://api.example.org/v1/search",
        "q=transformers",
        "api_key=***",
        "apikey=***",
        "refreshToken=***",
        "email=***",
        "mailto=***",
        "rows=10",
        "db=pubmed",
    ):
        assert expected in redacted_url

    serp_redacted = redact_secrets("GET https://mcp.serpapi.com/my_serp_secret_key/mcp failed")
    assert "my_serp_secret_key" not in serp_redacted
    assert "https://mcp.serpapi.com/***/mcp" in serp_redacted

    raw_msg = f"raw={secret_val}"
    q_none = f"qnone={urllib.parse.quote(secret_val, safe='')}"
    q_slash = f"qslash={urllib.parse.quote(secret_val, safe='/')}"
    for sample in (raw_msg, q_none, q_slash):
        cleaned = redact_secrets(sample)
        assert secret_val not in cleaned
        assert urllib.parse.quote(secret_val, safe="") not in cleaned
        assert urllib.parse.quote(secret_val, safe="/") not in cleaned
        assert "***" in cleaned


def test_safe_search_redacts_http_status_error_and_blocked_error(monkeypatch) -> None:
    monkeypatch.setenv("SPRINGER_API_KEY", "springer_tok_abc")
    monkeypatch.setenv("IEEE_API_KEY", "ieee_tok_xyz")

    class FailingHTTPProvider(BaseProvider):
        async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
            req = httpx.Request(
                "GET",
                "https://api.springernature.com/meta/v2/json?q=rag&api_key=springer_tok_abc&apikey=ieee_tok_xyz",
            )
            resp = httpx.Response(401, request=req)
            resp.raise_for_status()
            return []

    class FailingBlockedProvider(BaseProvider):
        async def search(self, query: str, limit: int, client: httpx.AsyncClient) -> list[PaperRecord]:
            raise ProviderBlockedError(
                "Blocked at https://serpapi.com/search.json?q=rag&api_key=serp_leak_999",
                http_status=403,
            )

    springer = FailingHTTPProvider(PROVIDER_SPECS_BY_ID["springer_nature"])
    scholar = FailingBlockedProvider(PROVIDER_SPECS_BY_ID["google_scholar"])
    monkeypatch.setenv("SERPAPI_API_KEY", "serp_leak_999")

    async def run() -> tuple[object, object]:
        async with httpx.AsyncClient() as client:
            r1 = await springer.safe_search("rag", limit=5, client=client)
            r2 = await scholar.safe_search("rag", limit=5, client=client)
            return r1, r2

    res_err, res_blocked = asyncio.run(run())
    assert res_err.status == "error"
    assert res_err.http_status == 401
    assert "springer_tok_abc" not in res_err.message
    assert "ieee_tok_xyz" not in res_err.message
    assert "api_key=***" in res_err.message
    assert "apikey=***" in res_err.message

    assert res_blocked.status == "blocked"
    assert "serp_leak_999" not in res_blocked.message
    assert "api_key=***" in res_blocked.message


def test_resolve_nasa_ads_base_url_and_provider_validation(monkeypatch) -> None:
    monkeypatch.delenv("SITAKA_ALLOW_CUSTOM_ENDPOINTS", raising=False)
    assert resolve_nasa_ads_base_url("scixplorer") == "https://api.scixplorer.org/v1/search/query"
    assert resolve_nasa_ads_base_url("adsabs") == "https://api.adsabs.harvard.edu/v1/search/query"

    with pytest.raises(ValueError, match="allowlist"):
        resolve_nasa_ads_base_url("https://custom.ads.example.org/v1/search/query")

    monkeypatch.setenv("SITAKA_ALLOW_CUSTOM_ENDPOINTS", "1")
    assert (
        resolve_nasa_ads_base_url("https://custom.ads.example.org/v1/search/query")
        == "https://custom.ads.example.org/v1/search/query"
    )

    for bad_url in (
        "http://api.adsabs.harvard.edu/v1/search/query",
        "file:///etc/passwd",
        "https://user:pass@api.scixplorer.org/v1/search/query",
        "https://api.scixplorer.org/v1/search/query with spaces",
        "https://127.0.0.1/v1/search/query",
        "https://169.254.169.254/v1/search/query",
    ):
        with pytest.raises(ValueError):
            resolve_nasa_ads_base_url(bad_url)
    monkeypatch.delenv("SITAKA_ALLOW_CUSTOM_ENDPOINTS", raising=False)

    monkeypatch.setenv("NASA_ADS_API_KEY", "ads_bearer_secret_42")
    ads = get_provider("nasa_ads")

    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json={"response": {"docs": []}})

    async def run_bad(bad_val: str) -> object:
        monkeypatch.setenv("NASA_ADS_BASE_URL", bad_val)
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await ads.safe_search("exoplanets", limit=3, client=client)

    for bad_url in (
        "http://ads.internal.test/v1/search",
        "file:///tmp/ads",
        "https://user:pass@ads.internal.test/v1/search",
        "https://ads.internal.test/bad path",
    ):
        res = asyncio.run(run_bad(bad_url))
        assert res.status == "error"
        assert "ads_bearer_secret_42" not in res.message
    assert calls == 0

    monkeypatch.setenv("NASA_ADS_BASE_URL", "adsabs")

    async def run_good() -> object:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await ads.safe_search("exoplanets", limit=3, client=client)

    ok_res = asyncio.run(run_good())
    assert ok_res.status == "ok"
    assert calls == 1
