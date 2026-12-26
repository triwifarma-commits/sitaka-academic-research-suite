"""Tests for the upgraded zero-dependency async Sitaka Unified MCP stdio server."""

from __future__ import annotations

import asyncio
import io
import json
import os
from pathlib import Path

import httpx
import pytest

from sitaka_research import cli, mcp_server
from sitaka_research.mcp_prompts import get_prompt_messages
from sitaka_research.models import PaperRecord, ProviderSearchResult


def test_mcp_initialize_tools_list_resources_and_logging() -> None:
    init_resp = mcp_server.handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2025-06-18", "clientInfo": {"name": "test"}},
        }
    )
    assert init_resp is not None
    assert init_resp["result"]["protocolVersion"] == "2025-06-18"
    assert init_resp["result"]["serverInfo"]["name"] == "sitaka-mcp"
    caps = init_resp["result"]["capabilities"]
    assert "tools" in caps and "resources" in caps and "prompts" in caps and "completions" in caps and "logging" in caps

    # Unknown future version negotiates to latest supported (2025-06-18).
    future_init = mcp_server.handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "initialize",
            "params": {"protocolVersion": "2099-01-01"},
        }
    )
    assert future_init is not None
    assert future_init["result"]["protocolVersion"] == "2025-06-18"

    assert mcp_server.handle_jsonrpc_message({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None

    list_resp = mcp_server.handle_jsonrpc_message({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
    assert list_resp is not None
    tools = list_resp["result"]["tools"]
    tool_names = [t["name"] for t in tools]
    assert tool_names == [
        "search_papers",
        "verify_doi",
        "resolve_identifier",
        "format_citations",
        "list_providers",
        "doctor",
        "supp_ai_lookup",
        "journal_rank_lookup",
        "shamela_search",
        "shamela_open",
        "open_setup_wizard",
        "setup_wizard_get_state",
        "setup_wizard_save_email",
        "setup_wizard_test_key",
        "setup_wizard_save_env",
        "setup_wizard_preview_mcp",
        "setup_wizard_apply_mcp",
        "setup_wizard_uninstall_mcp",
        "setup_wizard_mendeley_login",
    ]
    for tool in tools:
        assert "annotations" in tool
        assert "outputSchema" in tool
        if not tool["name"].startswith("setup_wizard_save_") and tool["name"] not in (
            "setup_wizard_apply_mcp",
            "setup_wizard_uninstall_mcp",
            "setup_wizard_mendeley_login",
        ):
            assert tool["annotations"]["readOnlyHint"] is True

    res_list = mcp_server.handle_jsonrpc_message({"jsonrpc": "2.0", "id": 4, "method": "resources/list"})
    assert res_list is not None
    uris = [r["uri"] for r in res_list["result"]["resources"]]
    assert uris == ["sitaka://providers", "sitaka://config/status", "ui://sitaka/setup-wizard.html"]

    tpl_list = mcp_server.handle_jsonrpc_message({"jsonrpc": "2.0", "id": 5, "method": "resources/templates/list"})
    assert tpl_list is not None
    assert tpl_list["result"]["resourceTemplates"][0]["uriTemplate"] == "sitaka://providers/{provider_id}"

    read_prov = mcp_server.handle_jsonrpc_message(
        {"jsonrpc": "2.0", "id": 6, "method": "resources/read", "params": {"uri": "sitaka://providers/openalex"}}
    )
    assert read_prov is not None
    prov_doc = json.loads(read_prov["result"]["contents"][0]["text"])
    assert prov_doc["spec"]["id"] == "openalex"
    assert prov_doc["documentation_markdown"] is not None

    read_missing = mcp_server.handle_jsonrpc_message(
        {"jsonrpc": "2.0", "id": 7, "method": "resources/read", "params": {"uri": "sitaka://providers/does_not_exist"}}
    )
    assert read_missing is not None
    assert read_missing["error"]["code"] == -32002

    log_ok = mcp_server.handle_jsonrpc_message(
        {"jsonrpc": "2.0", "id": 8, "method": "logging/setLevel", "params": {"level": "debug"}}
    )
    assert log_ok is not None and log_ok["result"] == {}

    log_bad = mcp_server.handle_jsonrpc_message(
        {"jsonrpc": "2.0", "id": 9, "method": "logging/setLevel", "params": {"level": "verbose"}}
    )
    assert log_bad is not None and log_bad["error"]["code"] == -32602


def test_mcp_tools_call_all_nine_tools(monkeypatch) -> None:
    lp_resp = mcp_server.handle_jsonrpc_message(
        {"jsonrpc": "2.0", "id": 10, "method": "tools/call", "params": {"name": "list_providers", "arguments": {}}}
    )
    assert lp_resp is not None
    assert lp_resp["result"]["isError"] is False
    assert lp_resp["result"]["structuredContent"]["total"] == 25

    lp_free = mcp_server.handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 101,
            "method": "tools/call",
            "params": {"name": "list_providers", "arguments": {"tier": "free"}},
        }
    )
    assert lp_free is not None
    assert 0 < lp_free["result"]["structuredContent"]["total"] < 25

    doc_resp = mcp_server.handle_jsonrpc_message(
        {"jsonrpc": "2.0", "id": 11, "method": "tools/call", "params": {"name": "doctor", "arguments": {}}}
    )
    assert doc_resp is not None
    doc_sc = doc_resp["result"]["structuredContent"]
    assert doc_sc["total_providers"] == 25
    assert set(doc_sc["tools"]) == {"uv", "uvx", "git", "npx"}
    assert "supp_ai" in doc_sc and "server_version" in doc_sc and "python_version" in doc_sc

    async def fake_search_all(query: str, limit_per_provider: int = 5, provider_ids=None, tier_mode=None):
        return (
            [
                PaperRecord(
                    title="Older Closed Paper",
                    provider="openalex",
                    authors=["Ada Lovelace"],
                    year=2020,
                    doi="10.1000/mcp.old",
                    citations=5,
                    open_access=False,
                    abstract="Older abstract.",
                ),
                PaperRecord(
                    title="Unified MCP Paper",
                    provider="openalex",
                    authors=["Grace Hopper"],
                    year=2025,
                    doi="10.1000/mcp.1",
                    citations=99,
                    open_access=True,
                    abstract="Unified abstract.",
                ),
            ],
            [ProviderSearchResult(provider_id="openalex", status="ok", papers=[], elapsed_ms=42.5, http_status=200)],
        )

    monkeypatch.setattr(mcp_server, "search_all", fake_search_all)
    search_resp = mcp_server.handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 12,
            "method": "tools/call",
            "params": {
                "name": "search_papers",
                "arguments": {
                    "query": "rag",
                    "limit": 2,
                    "providers": ["openalex"],
                    "tier": "free",
                    "year_from": 2022,
                    "open_access_only": True,
                    "sort_by": "citations",
                    "include_abstracts": False,
                },
            },
        }
    )
    assert search_resp is not None
    assert search_resp["result"]["isError"] is False
    sc = search_resp["result"]["structuredContent"]
    assert sc["total_before_filters"] == 2
    assert sc["total_unique"] == 1
    assert sc["papers"][0]["doi"] == "10.1000/mcp.1"
    assert "abstract" not in sc["papers"][0]
    assert "pmid" not in sc["papers"][0]  # compact=True default omits null extended keys
    assert sc["provider_summary"][0]["elapsed_ms"] == 42.5

    async def fake_verify_doi(doi: str, **kwargs):
        return {
            "status": "VERIFIED",
            "canonical_doi": "10.1000/mcp.1",
            "doi_url": "https://doi.org/10.1000/mcp.1",
            "paper": {"title": "Unified MCP Paper"},
            "integrity": {"is_retracted": False, "notices": []},
            "mismatch_report": {"checked": False, "has_mismatch": False, "discrepancies": []},
            "citations": {"apa7": {"reference": "Hopper, G. (2025).", "in_text": "(Hopper, 2025)"}},
            "provider_summary": [],
        }

    monkeypatch.setattr(mcp_server, "verify_doi", fake_verify_doi)
    vd_resp = mcp_server.handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 13,
            "method": "tools/call",
            "params": {"name": "verify_doi", "arguments": {"doi": "10.1000/mcp.1"}},
        }
    )
    assert vd_resp is not None and vd_resp["result"]["isError"] is False
    assert vd_resp["result"]["structuredContent"]["status"] == "VERIFIED"

    async def fake_resolve_identifier(identifier: str, **kwargs):
        return {
            "found": True,
            "id_type": "arxiv",
            "canonical_id": "1706.03762",
            "paper": {"title": "Attention Is All You Need"},
            "citations": {},
            "provider_summary": [],
        }

    monkeypatch.setattr(mcp_server, "resolve_identifier", fake_resolve_identifier)
    ri_resp = mcp_server.handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 14,
            "method": "tools/call",
            "params": {"name": "resolve_identifier", "arguments": {"identifier": "arXiv:1706.03762"}},
        }
    )
    assert ri_resp is not None and ri_resp["result"]["isError"] is False

    async def fake_shamela_search(keywords, **kwargs):
        return {
            "source": "shamela",
            "endpoint": "https://mcp.shamela.ws",
            "keywords": list(keywords),
            "difficulty": kwargs.get("difficulty", "medium"),
            "layers": [],
            "evidence": {"sources": []},
            "next_cursor": None,
            "notice": None,
        }

    async def fake_shamela_open(book_id, page_id, **kwargs):
        return {
            "source": "shamela",
            "endpoint": "https://mcp.shamela.ws",
            "book_id": book_id,
            "page_id": page_id,
            "url": f"https://shamela.ws/book/{book_id}/{page_id}",
            "page": {"text": "نص"},
        }

    monkeypatch.setattr(mcp_server, "search_shamela", fake_shamela_search)
    monkeypatch.setattr(mcp_server, "open_shamela_page", fake_shamela_open)

    sh_s = mcp_server.handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 141,
            "method": "tools/call",
            "params": {"name": "shamela_search", "arguments": {"keywords": ["المطلق والمقيد"], "difficulty": "easy"}},
        }
    )
    assert sh_s is not None and sh_s["result"]["isError"] is False
    assert sh_s["result"]["structuredContent"]["source"] == "shamela"

    sh_o = mcp_server.handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 142,
            "method": "tools/call",
            "params": {"name": "shamela_open", "arguments": {"book_id": 10641, "page_id": 2424}},
        }
    )
    assert sh_o is not None and sh_o["result"]["isError"] is False
    assert sh_o["result"]["structuredContent"]["url"] == "https://shamela.ws/book/10641/2424"
    assert ri_resp["result"]["structuredContent"]["canonical_id"] == "1706.03762"

    fc_resp = mcp_server.handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 15,
            "method": "tools/call",
            "params": {
                "name": "format_citations",
                "arguments": {
                    "paper": {
                        "title": "Grounded Science",
                        "authors": ["Ada Lovelace"],
                        "year": 2025,
                        "doi": "10.1000/grounded.1",
                    },
                    "styles": ["apa7", "bibtex"],
                },
            },
        }
    )
    assert fc_resp is not None and fc_resp["result"]["isError"] is False
    fc_sc = fc_resp["result"]["structuredContent"]
    assert "(Lovelace, 2025)" == fc_sc["apa7"]["in_text"]
    assert "@misc{" in fc_sc["bibtex"]

    async def fake_supp_ai(agent: str, with_agent=None, limit: int = 10, force_online: bool = False, **kwargs):
        return {"mode": "live_api", "agent": {"preferred_name": agent}, "interactions_total": 1, "interactions": []}

    monkeypatch.setattr(mcp_server, "query_supp_ai", fake_supp_ai)
    supp_resp = mcp_server.handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 16,
            "method": "tools/call",
            "params": {"name": "supp_ai_lookup", "arguments": {"agent": "ginkgo", "limit": 3}},
        }
    )
    assert supp_resp is not None
    assert supp_resp["result"]["isError"] is False
    assert supp_resp["result"]["structuredContent"]["agent"]["preferred_name"] == "ginkgo"


def test_mcp_strict_validation_and_serve_stdio() -> None:
    bad_tool = mcp_server.handle_jsonrpc_message(
        {"jsonrpc": "2.0", "id": 20, "method": "tools/call", "params": {"name": "nonexistent", "arguments": {}}}
    )
    assert bad_tool is not None and bad_tool["result"]["isError"] is True

    bad_query = mcp_server.handle_jsonrpc_message(
        {"jsonrpc": "2.0", "id": 21, "method": "tools/call", "params": {"name": "search_papers", "arguments": {"query": ""}}}
    )
    assert bad_query is not None and bad_query["result"]["isError"] is True

    bool_limit = mcp_server.handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 22,
            "method": "tools/call",
            "params": {"name": "search_papers", "arguments": {"query": "rag", "limit": True}},
        }
    )
    assert bool_limit is not None and bool_limit["result"]["isError"] is True

    unknown_provider = mcp_server.handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 23,
            "method": "tools/call",
            "params": {"name": "search_papers", "arguments": {"query": "rag", "providers": ["not_a_provider"]}},
        }
    )
    assert unknown_provider is not None and unknown_provider["result"]["isError"] is True
    assert "structuredContent" not in unknown_provider["result"]
    err_payload = json.loads(unknown_provider["result"]["content"][0]["text"])
    assert err_payload["unknown_providers"] == ["not_a_provider"]

    in_buf = io.StringIO(
        "{invalid json\n"
        '{"jsonrpc": "2.0", "id": 1, "method": "ping"}\n'
        '{"jsonrpc": "2.0", "id": [], "method": "ping"}\n'
        '{"jsonrpc": "2.0", "id": 2, "method": "unknown/method"}\n'
    )
    out_buf = io.StringIO()
    rc = mcp_server.serve_stdio(in_buf, out_buf)
    assert rc == 0
    lines = [json.loads(line) for line in out_buf.getvalue().splitlines() if line.strip()]
    assert lines[0]["error"]["code"] == -32700
    assert lines[1]["id"] == 1 and lines[1]["result"] == {}
    assert lines[2]["error"]["code"] == -32600
    assert lines[3]["id"] == 2 and lines[3]["error"]["code"] == -32601


@pytest.mark.asyncio
async def test_mcp_async_concurrency_progress_cancellation_and_stdout_isolation(monkeypatch) -> None:
    started_slow = asyncio.Event()

    async def fake_search_all(query: str, limit_per_provider: int = 5, provider_ids=None, tier_mode=None):
        # Accidental print to stdout must NOT corrupt JSON-RPC protocol stream.
        print("NOISY DEBUG PRINT THAT MUST GO TO STDERR")
        if query == "slow":
            started_slow.set()
            await asyncio.sleep(5.0)
        elif query == "medium":
            await asyncio.sleep(0.05)
        return (
            [PaperRecord(title=f"Paper {query}", provider="openalex", year=2025)],
            [ProviderSearchResult(provider_id="openalex", status="ok", papers=[])],
        )

    monkeypatch.setattr(mcp_server, "search_all", fake_search_all)

    # Custom blocking-line reader backed by a queue so we can send cancellation after slow starts.
    import queue

    q: queue.Queue[str] = queue.Queue()

    class QueueStream:
        def readline(self) -> str:
            return q.get()

    out_buf = io.StringIO()
    q.put(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": "slow-1",
                "method": "tools/call",
                "params": {"name": "search_papers", "arguments": {"query": "slow"}},
            }
        )
        + "\n"
    )
    q.put(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": "fast-2",
                "method": "tools/call",
                "params": {
                    "name": "search_papers",
                    "arguments": {"query": "fast"},
                    "_meta": {"progressToken": "tok-fast"},
                },
            }
        )
        + "\n"
    )

    server = mcp_server.SitakaMCPServer(max_concurrent_requests=4, request_timeout=10.0)
    serve_task = asyncio.create_task(server.serve_stdio_async(QueueStream(), out_buf))  # type: ignore[arg-type]

    await asyncio.wait_for(started_slow.wait(), timeout=2.0)
    q.put(json.dumps({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": "slow-1"}}) + "\n")
    q.put("")  # EOF

    rc = await asyncio.wait_for(serve_task, timeout=3.0)
    assert rc == 0

    raw_lines = [line for line in out_buf.getvalue().splitlines() if line.strip()]
    assert all("NOISY DEBUG PRINT" not in line for line in raw_lines)
    frames = [json.loads(line) for line in raw_lines]

    progress_frames = [f for f in frames if f.get("method") == "notifications/progress"]
    assert len(progress_frames) >= 2
    assert all(f["params"]["progressToken"] == "tok-fast" for f in progress_frames)

    responses = {f["id"]: f for f in frames if "id" in f}
    assert "fast-2" in responses
    assert responses["fast-2"]["result"]["structuredContent"]["papers"][0]["title"] == "Paper fast"
    assert "slow-1" not in responses


def test_cli_verify_doi_and_resolve_json(monkeypatch, capsys) -> None:
    async def fake_verify_doi(doi: str, **kwargs):
        return {
            "status": "VERIFIED",
            "canonical_doi": "10.1000/cli.1",
            "doi_url": "https://doi.org/10.1000/cli.1",
            "paper": {"title": "CLI Paper"},
            "integrity": {},
            "mismatch_report": {"checked": False, "has_mismatch": False, "discrepancies": []},
            "citations": {},
            "provider_summary": [],
        }

    async def fake_resolve(identifier: str, **kwargs):
        return {
            "found": True,
            "id_type": "arxiv",
            "canonical_id": "1706.03762",
            "paper": {"title": "Attention Is All You Need"},
            "citations": {},
            "provider_summary": [],
        }

    monkeypatch.setattr(cli, "verify_doi", fake_verify_doi)
    monkeypatch.setattr(cli, "resolve_identifier", fake_resolve)

    assert cli.main(["verify-doi", "10.1000/cli.1", "--json"]) == 0
    out_v = json.loads(capsys.readouterr().out)
    assert out_v["status"] == "VERIFIED"

    assert cli.main(["resolve", "arXiv:1706.03762", "--json"]) == 0
    out_r = json.loads(capsys.readouterr().out)
    assert out_r["found"] is True and out_r["id_type"] == "arxiv"


@pytest.mark.asyncio
async def test_mcp_progress_for_supp_ai_and_shamela_tools(monkeypatch) -> None:
    async def fake_supp_ai(agent: str, with_agent=None, limit: int = 10, force_online: bool = False, **kwargs):
        return {"mode": "live_api", "agent": {"preferred_name": agent}, "interactions": []}

    async def fake_shamela_search(keywords, **kwargs):
        return {"source": "shamela", "endpoint": "https://mcp.shamela.ws", "keywords": list(keywords), "layers": [], "evidence": {}}

    async def fake_shamela_open(book_id, page_id, **kwargs):
        return {"source": "shamela", "book_id": book_id, "page_id": page_id, "url": f"https://shamela.ws/book/{book_id}/{page_id}"}

    monkeypatch.setattr(mcp_server, "query_supp_ai", fake_supp_ai)
    monkeypatch.setattr(mcp_server, "search_shamela", fake_shamela_search)
    monkeypatch.setattr(mcp_server, "open_shamela_page", fake_shamela_open)

    server = mcp_server.SitakaMCPServer()
    notifications: list[dict] = []

    async def capture(note: dict) -> None:
        notifications.append(note)

    for idx, (tool_name, args) in enumerate(
        (
            ("supp_ai_lookup", {"agent": "ginkgo"}),
            ("shamela_search", {"keywords": ["البيوع"]}),
            ("shamela_open", {"book_id": 100, "page_id": 12}),
        ),
        start=1,
    ):
        tok = f"tok-{tool_name}"
        resp = await server.handle_message(
            {
                "jsonrpc": "2.0",
                "id": idx,
                "method": "tools/call",
                "params": {"name": tool_name, "arguments": args, "_meta": {"progressToken": tok}},
            },
            emit_notification=capture,
        )
        assert resp is not None and resp["result"]["isError"] is False
        matching = [n for n in notifications if n.get("params", {}).get("progressToken") == tok]
        assert len(matching) == 2
        assert matching[0]["params"]["progress"] == 0.0
        assert matching[1]["params"]["progress"] == 1.0


@pytest.mark.asyncio
async def test_mcp_rejects_duplicate_in_flight_request_id(monkeypatch) -> None:
    import queue

    started = asyncio.Event()
    release = asyncio.Event()

    async def slow_search(query: str, limit_per_provider: int = 5, provider_ids=None, tier_mode=None):
        started.set()
        await release.wait()
        return ([PaperRecord(title="Done", provider="openalex", year=2025)], [])

    monkeypatch.setattr(mcp_server, "search_all", slow_search)

    q: queue.Queue[str] = queue.Queue()

    class QueueStream:
        def readline(self) -> str:
            return q.get()

    out_buf = io.StringIO()
    req = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": "dup-1",
            "method": "tools/call",
            "params": {"name": "search_papers", "arguments": {"query": "test"}},
        }
    ) + "\n"
    q.put(req)

    server = mcp_server.SitakaMCPServer(max_concurrent_requests=4, request_timeout=5.0)
    serve_task = asyncio.create_task(server.serve_stdio_async(QueueStream(), out_buf))  # type: ignore[arg-type]

    await asyncio.wait_for(started.wait(), timeout=2.0)
    q.put(req)  # duplicate in-flight id
    await asyncio.sleep(0.05)
    release.set()
    q.put("")

    rc = await asyncio.wait_for(serve_task, timeout=3.0)
    assert rc == 0
    frames = [json.loads(line) for line in out_buf.getvalue().splitlines() if line.strip()]
    err_frames = [f for f in frames if "error" in f]
    ok_frames = [f for f in frames if "result" in f]
    assert len(err_frames) == 1
    assert err_frames[0]["id"] == "dup-1"
    assert err_frames[0]["error"]["code"] == -32600
    assert "duplicate" in err_frames[0]["error"]["message"].lower()
    assert len(ok_frames) == 1 and ok_frames[0]["id"] == "dup-1"


def test_mcp_live_env_reload_preserves_host_env(tmp_path, monkeypatch) -> None:
    import os

    env_file = tmp_path / ".env"
    env_file.write_text("SITAKA_TEST_RELOAD_KEY=initial_val\nSITAKA_TEST_HOST_KEY=from_dotenv\n", encoding="utf-8")

    monkeypatch.setenv("SITAKA_TEST_HOST_KEY", "from_host_process")
    monkeypatch.delenv("SITAKA_TEST_RELOAD_KEY", raising=False)
    monkeypatch.setattr(mcp_server, "_candidate_env_paths", lambda: [env_file])
    monkeypatch.setattr(mcp_server, "load_env", lambda: None)
    mcp_server._reset_env_reload_state()

    try:
        # First load: snapshots host env, then update file to trigger mtime reload
        mcp_server._refresh_env_if_changed()
        assert os.environ["SITAKA_TEST_HOST_KEY"] == "from_host_process"

        # Rewrite .env with updated value and bumped mtime
        env_file.write_text("SITAKA_TEST_RELOAD_KEY=updated_val\nSITAKA_TEST_HOST_KEY=overwritten_attempt\n", encoding="utf-8")
        st = env_file.stat()
        os.utime(env_file, ns=(st.st_atime_ns, st.st_mtime_ns + 2_000_000_000))

        mcp_server._refresh_env_if_changed()
        assert os.environ["SITAKA_TEST_RELOAD_KEY"] == "updated_val"
        assert os.environ["SITAKA_TEST_HOST_KEY"] == "from_host_process"
    finally:
        monkeypatch.delenv("SITAKA_TEST_RELOAD_KEY", raising=False)
        mcp_server._reset_env_reload_state()


def test_mcp_prompts_list_and_get_all_eleven_modes() -> None:
    list_resp = mcp_server.handle_jsonrpc_message({"jsonrpc": "2.0", "id": 30, "method": "prompts/list"})
    assert list_resp is not None
    prompts = list_resp["result"]["prompts"]
    names = [p["name"] for p in prompts]
    assert names == [
        "sitaka_research",
        "sitaka_cite",
        "sitaka_doi",
        "sitaka_gap",
        "sitaka_write",
        "sitaka_polish",
        "sitaka_publish",
        "sitaka_word",
        "sitaka_audit",
        "sitaka_extract",
        "sitaka_mendeley",
    ]

    sample_args = {
        "sitaka_research": {"topic": "RAG in pharmacy", "tier": "balanced", "providers": "openalex,pubmed"},
        "sitaka_cite": {"draft": "Ginkgo interacts with warfarin.", "citation_style": "apa7"},
        "sitaka_doi": {"doi": "10.1038/nature12373", "expected_year": "2013"},
        "sitaka_gap": {"focus": "LLM citation hallucination", "mode": "gap_map"},
        "sitaka_write": {"topic": "Clinical RAG evaluation", "format": "imrad"},
        "sitaka_polish": {"text": "This paper delves into robust paradigms.", "language": "en"},
        "sitaka_publish": {"manuscript_summary": "Systematic review of RAG.", "venue_tier": "scopus"},
        "sitaka_word": {"source_path": "drafts/ch1.md", "paper_size": "a4"},
        "sitaka_audit": {"source_path": "manuscript.pdf", "audit_scope": "full_manuscript"},
        "sitaka_extract": {"target": "10.1038/nature12373", "stage": "end_to_end", "output_format": "json"},
        "sitaka_mendeley": {"source_path": "drafts/ch1_CiteKey.md", "style": "apa-7th.csl", "word_field": "csl"},
    }
    for idx, (prompt_name, args) in enumerate(sample_args.items(), start=31):
        resp = mcp_server.handle_jsonrpc_message(
            {
                "jsonrpc": "2.0",
                "id": idx,
                "method": "prompts/get",
                "params": {"name": prompt_name, "arguments": args},
            }
        )
        assert resp is not None and "result" in resp
        msgs = resp["result"]["messages"]
        assert len(msgs) == 1 and msgs[0]["role"] == "user"
        assert "Zero Hallucination" in msgs[0]["content"]["text"]

    # Legacy alias sitaka_export still resolves cleanly without duplicating prompts/list.
    alias_resp = mcp_server.handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 99,
            "method": "prompts/get",
            "params": {"name": "sitaka_export", "arguments": {"source_path": "drafts/ch1.md", "paper_size": "a4"}},
        }
    )
    assert alias_resp is not None and "result" in alias_resp
    assert "Mode H" in alias_resp["result"]["messages"][0]["content"]["text"]

    # Missing required argument -> -32602
    missing_arg = mcp_server.handle_jsonrpc_message(
        {"jsonrpc": "2.0", "id": 40, "method": "prompts/get", "params": {"name": "sitaka_doi", "arguments": {}}}
    )
    assert missing_arg is not None and missing_arg["error"]["code"] == -32602

    # Unknown prompt -> -32602
    unknown_prompt = mcp_server.handle_jsonrpc_message(
        {"jsonrpc": "2.0", "id": 41, "method": "prompts/get", "params": {"name": "nonexistent_prompt"}}
    )
    assert unknown_prompt is not None and unknown_prompt["error"]["code"] == -32602


def test_mcp_prompts_disabled_via_env_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SITAKA_DISABLE_MCP_PROMPTS", "1")

    init_resp = mcp_server.handle_jsonrpc_message(
        {"jsonrpc": "2.0", "id": 42, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}
    )
    assert init_resp is not None and "result" in init_resp
    caps = init_resp["result"]["capabilities"]
    assert "prompts" not in caps
    assert "tools" in caps

    list_resp = mcp_server.handle_jsonrpc_message({"jsonrpc": "2.0", "id": 43, "method": "prompts/list"})
    assert list_resp is not None and list_resp["result"]["prompts"] == []

    get_resp = mcp_server.handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 44,
            "method": "prompts/get",
            "params": {"name": "sitaka_research", "arguments": {"topic": "RAG"}},
        }
    )
    assert get_resp is not None and get_resp["error"]["code"] == -32601

    tools_resp = mcp_server.handle_jsonrpc_message({"jsonrpc": "2.0", "id": 45, "method": "tools/list"})
    assert tools_resp is not None and len(tools_resp["result"]["tools"]) > 0


def test_mcp_completion_complete_resource_and_prompt() -> None:
    # 1. ref/resource: provider_id prefix match
    res_comp = mcp_server.handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 50,
            "method": "completion/complete",
            "params": {
                "ref": {"type": "ref/resource", "uri": "sitaka://providers/{provider_id}"},
                "argument": {"name": "provider_id", "value": "open"},
            },
        }
    )
    assert res_comp is not None and "result" in res_comp
    vals = res_comp["result"]["completion"]["values"]
    assert vals == ["openaire", "openalex", "opencitations"]
    assert res_comp["result"]["completion"]["total"] == 3
    assert res_comp["result"]["completion"]["hasMore"] is False

    # 2. ref/prompt: enum completion
    tier_comp = mcp_server.handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 51,
            "method": "completion/complete",
            "params": {
                "ref": {"type": "ref/prompt", "name": "sitaka_research"},
                "argument": {"name": "tier", "value": "b"},
            },
        }
    )
    assert tier_comp is not None
    assert tier_comp["result"]["completion"]["values"] == ["balanced"]

    # 3. ref/prompt: comma-separated providers completion excludes already-selected providers
    csv_comp = mcp_server.handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 52,
            "method": "completion/complete",
            "params": {
                "ref": {"type": "ref/prompt", "name": "sitaka_research"},
                "argument": {"name": "providers", "value": "openalex,open"},
            },
        }
    )
    assert csv_comp is not None
    assert csv_comp["result"]["completion"]["values"] == ["openalex,openaire", "openalex,opencitations"]

    # 4. Unknown ref -> -32602
    bad_ref = mcp_server.handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 53,
            "method": "completion/complete",
            "params": {
                "ref": {"type": "ref/prompt", "name": "unknown"},
                "argument": {"name": "tier", "value": ""},
            },
        }
    )
    assert bad_ref is not None and bad_ref["error"]["code"] == -32602


def test_mcp_setup_wizard_app_resource_metadata_and_tools(tmp_path, monkeypatch) -> None:
    from sitaka_research import setup_core

    # 1. Verify tool metadata (_meta entrypoints and visibility=['app'])
    list_resp = mcp_server.handle_jsonrpc_message({"jsonrpc": "2.0", "id": 60, "method": "tools/list"})
    assert list_resp is not None
    tools_by_name = {t["name"]: t for t in list_resp["result"]["tools"]}
    launch = tools_by_name["open_setup_wizard"]
    assert launch["_meta"]["ui"]["resourceUri"] == "ui://sitaka/setup-wizard.html"
    entrypoints = launch["_meta"]["com.google.antigravity/ui"]["entrypoints"]
    assert {ep["type"] for ep in entrypoints} == {"aux_pane", "global"}

    for app_tool in (
        "setup_wizard_get_state",
        "setup_wizard_save_email",
        "setup_wizard_test_key",
        "setup_wizard_save_env",
        "setup_wizard_preview_mcp",
        "setup_wizard_apply_mcp",
        "setup_wizard_uninstall_mcp",
        "setup_wizard_mendeley_login",
    ):
        assert tools_by_name[app_tool]["_meta"]["ui"]["visibility"] == ["app"]

    # 2. Verify UI resource serves bundled single-file HTML (<10 MiB) with MCP App MIME type
    ui_read = mcp_server.handle_jsonrpc_message(
        {"jsonrpc": "2.0", "id": 61, "method": "resources/read", "params": {"uri": "ui://sitaka/setup-wizard.html"}}
    )
    assert ui_read is not None and "result" in ui_read
    content_item = ui_read["result"]["contents"][0]
    assert content_item["mimeType"] == "text/html;profile=mcp-app"
    assert content_item["_meta"]["ui"]["prefersBorder"] is False
    assert "<!DOCTYPE html>" in content_item["text"]
    assert len(content_item["text"].encode("utf-8")) < 10 * 1024 * 1024

    # 3. Verify SITAKA_SETUP_APP_HTML override works
    custom_html = tmp_path / "custom.html"
    custom_html.write_text("<html><body>custom-override</body></html>", encoding="utf-8")
    monkeypatch.setenv("SITAKA_SETUP_APP_HTML", str(custom_html))
    override_read = mcp_server.handle_jsonrpc_message(
        {"jsonrpc": "2.0", "id": 62, "method": "resources/read", "params": {"uri": "ui://sitaka/setup-wizard.html"}}
    )
    assert override_read is not None
    assert "custom-override" in override_read["result"]["contents"][0]["text"]
    monkeypatch.delenv("SITAKA_SETUP_APP_HTML", raising=False)

    # 4. Verify launch tool with empty {} masks secrets & app-only tools work against temp .env + home
    env_file = tmp_path / ".env"
    env_file.write_text("SERPAPI_API_KEY=super_secret_serp_9999\nSITAKA_TIER_MODE=balanced\n", encoding="utf-8")
    monkeypatch.setattr(setup_core, "default_env_path", lambda: env_file)
    monkeypatch.setattr(setup_core.Path, "home", lambda: tmp_path)

    launch_resp = mcp_server.handle_jsonrpc_message(
        {"jsonrpc": "2.0", "id": 63, "method": "tools/call", "params": {"name": "open_setup_wizard", "arguments": {}}}
    )
    assert launch_resp is not None and launch_resp["result"]["isError"] is False
    serialized = json.dumps(launch_resp)
    assert "super_secret_serp_9999" not in serialized
    assert "supe...9999" in serialized

    # Save email via app-only tool
    email_resp = mcp_server.handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 64,
            "method": "tools/call",
            "params": {"name": "setup_wizard_save_email", "arguments": {"email": "researcher@univ.edu"}},
        }
    )
    assert email_resp is not None and email_resp["result"]["isError"] is False
    assert email_resp["result"]["structuredContent"]["state"]["shared_email"] == "researcher@univ.edu"

    # Save env update via app-only tool
    env_resp = mcp_server.handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 65,
            "method": "tools/call",
            "params": {"name": "setup_wizard_save_env", "arguments": {"updates": {"SITAKA_TIER_MODE": "full"}}},
        }
    )
    assert env_resp is not None and env_resp["result"]["isError"] is False
    assert env_resp["result"]["structuredContent"]["state"]["modes"]["SITAKA_TIER_MODE"] == "full"

    # Preview MCP (dry-run, zero writes, masked secret)
    prev_resp = mcp_server.handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 66,
            "method": "tools/call",
            "params": {
                "name": "setup_wizard_preview_mcp",
                "arguments": {"mcps": ["sitaka-mcp", "serpapi-mcp"], "hosts": ["antigravity"]},
            },
        }
    )
    assert prev_resp is not None and prev_resp["result"]["isError"] is False
    assert "super_secret_serp_9999" not in json.dumps(prev_resp)
    assert not (tmp_path / ".gemini" / "config" / "mcp_config.json").exists()

    # Apply MCP to temp home
    apply_resp = mcp_server.handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 67,
            "method": "tools/call",
            "params": {
                "name": "setup_wizard_apply_mcp",
                "arguments": {"mcps": ["sitaka-mcp"], "hosts": ["antigravity"]},
            },
        }
    )
    assert apply_resp is not None and apply_resp["result"]["isError"] is False
    merged_cfg = tmp_path / ".gemini" / "config" / "mcp_config.json"
    assert merged_cfg.is_file()
    assert "sitaka-mcp" in json.loads(merged_cfg.read_text(encoding="utf-8"))["mcpServers"]


@pytest.mark.asyncio
async def test_mcp_handle_message_redacts_secrets_in_error_and_log(monkeypatch) -> None:
    async def failing_search(*args, **kwargs):
        req = httpx.Request(
            "GET",
            "https://api.springernature.com/meta/v2/json?q=rag&api_key=springer_mcp_secret_999",
        )
        resp = httpx.Response(403, request=req)
        resp.raise_for_status()

    monkeypatch.setattr(mcp_server, "search_all", failing_search)

    server = mcp_server.SitakaMCPServer()
    notifications: list[dict] = []

    async def capture(note: dict) -> None:
        notifications.append(note)

    response = await server.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 901,
            "method": "tools/call",
            "params": {"name": "search_papers", "arguments": {"query": "rag"}},
        },
        emit_notification=capture,
    )

    assert response is not None
    assert response["result"]["isError"] is True
    serialized_resp = json.dumps(response)
    assert "springer_mcp_secret_999" not in serialized_resp
    assert "api_key=***" in serialized_resp

    error_logs = [
        n
        for n in notifications
        if n.get("method") == "notifications/message"
        and n.get("params", {}).get("level") == "error"
    ]
    assert len(error_logs) == 1
    serialized_log = json.dumps(error_logs[0])
    assert "springer_mcp_secret_999" not in serialized_log
    assert "api_key=***" in serialized_log


def test_setup_wizard_apply_mcp_preserves_partial_results_and_warnings(monkeypatch) -> None:
    def fake_apply(raw_mcps, raw_hosts, *, dry_run: bool, env_path=None):
        assert dry_run is False
        return {
            "ok": False,
            "dry_run": False,
            "mcps": ["hal-mcp"],
            "results": [
                {"host": "antigravity", "status": "merged", "message": "Merged 1 server(s)"},
                {"host": "cursor", "status": "error", "message": "Invalid JSON in mcp.json"},
            ],
            "warnings": ["Skipped pubmed-mcp because 'git' is not installed."],
        }

    monkeypatch.setattr(mcp_server, "preview_or_apply_stage4_mcp", fake_apply)
    resp = mcp_server.handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 902,
            "method": "tools/call",
            "params": {
                "name": "setup_wizard_apply_mcp",
                "arguments": {"mcps": ["hal-mcp"], "hosts": ["antigravity", "cursor"]},
            },
        }
    )
    assert resp is not None
    assert resp["result"]["isError"] is True
    payload = json.loads(resp["result"]["content"][0]["text"])
    assert payload["ok"] is False
    assert "cursor: Invalid JSON in mcp.json" in payload["error"]
    assert len(payload["results"]) == 2
    assert payload["warnings"] == ["Skipped pubmed-mcp because 'git' is not installed."]


def test_setup_wizard_test_key_use_saved_reads_env_without_exposing_secret(tmp_path: Path, monkeypatch) -> None:
    from sitaka_research import setup_core

    env_file = tmp_path / ".env"
    env_file.write_text("CORE_API_KEY=saved_core_secret_8888\n", encoding="utf-8")
    monkeypatch.setattr(setup_core, "default_env_path", lambda: env_file)

    seen_calls: list[tuple[str, str]] = []

    def fake_live_test(var: str, val: str):
        seen_calls.append((var, val))
        return "valid", "VALID (HTTP 200)"

    monkeypatch.setattr(mcp_server, "live_test_key", fake_live_test)
    resp = mcp_server.handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 903,
            "method": "tools/call",
            "params": {
                "name": "setup_wizard_test_key",
                "arguments": {"var": "CORE_API_KEY", "use_saved": True},
            },
        }
    )
    assert resp is not None and resp["result"]["isError"] is False
    assert seen_calls == [("CORE_API_KEY", "saved_core_secret_8888")]
    assert "saved_core_secret_8888" not in json.dumps(resp)
    assert resp["result"]["structuredContent"]["status"] == "valid"


def test_setup_wizard_test_key_openaire_secret_pairs_with_client_id(tmp_path: Path, monkeypatch) -> None:
    from sitaka_research import setup_core

    env_file = tmp_path / ".env"
    env_file.write_text("", encoding="utf-8")
    monkeypatch.setattr(setup_core, "default_env_path", lambda: env_file)
    for var in ("OPENAIRE_CLIENT_ID", "OPENAIRE_CLIENT_SECRET"):
        monkeypatch.delenv(var, raising=False)

    missing_resp = mcp_server.handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 904,
            "method": "tools/call",
            "params": {
                "name": "setup_wizard_test_key",
                "arguments": {"var": "OPENAIRE_CLIENT_SECRET", "value": "oa_sec_123"},
            },
        }
    )
    assert missing_resp is not None and missing_resp["result"]["isError"] is False
    assert missing_resp["result"]["structuredContent"]["status"] == "unverified"
    assert "OPENAIRE_CLIENT_ID" in missing_resp["result"]["structuredContent"]["message"]

    env_file.write_text("OPENAIRE_CLIENT_ID=oa_id_456\n", encoding="utf-8")
    paired_calls: list[tuple[str, str]] = []

    def fake_pair_test(client_id: str, client_secret: str):
        paired_calls.append((client_id, client_secret))
        return "valid", "VALID (HTTP 200)"

    monkeypatch.setattr(mcp_server, "live_test_openaire_client_credentials", fake_pair_test)
    paired_resp = mcp_server.handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 905,
            "method": "tools/call",
            "params": {
                "name": "setup_wizard_test_key",
                "arguments": {"var": "OPENAIRE_CLIENT_SECRET", "value": "oa_sec_123"},
            },
        }
    )
    assert paired_resp is not None and paired_resp["result"]["isError"] is False
    assert paired_calls == [("oa_id_456", "oa_sec_123")]
    assert paired_resp["result"]["structuredContent"]["status"] == "valid"


def test_mcp_security_hardening_supp_ai_shamela_and_env_reload(tmp_path: Path, monkeypatch) -> None:
    supp_tool = next(t for t in mcp_server.TOOL_DEFINITIONS if t["name"] == "supp_ai_lookup")
    assert "data_dir" not in supp_tool["inputSchema"]["properties"]

    resp_bad_dir = mcp_server.handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 910,
            "method": "tools/call",
            "params": {
                "name": "supp_ai_lookup",
                "arguments": {"agent": "ginkgo", "data_dir": str(tmp_path)},
            },
        }
    )
    assert resp_bad_dir is not None and resp_bad_dir["result"]["isError"] is True
    assert "not supported over MCP" in resp_bad_dir["result"]["content"][0]["text"]

    async def fail_shamela(*_a, **_kw):
        raise RuntimeError("failed contacting https://mcp.shamela.ws/?api_key=shamela_tok_999")

    monkeypatch.setattr(mcp_server, "search_shamela", fail_shamela)
    monkeypatch.setattr(mcp_server, "open_shamela_page", fail_shamela)

    for tid, tname, args in (
        (911, "shamela_search", {"keywords": ["فقه"]}),
        (912, "shamela_open", {"book_id": 1, "page_id": 1}),
    ):
        err_resp = mcp_server.handle_jsonrpc_message(
            {
                "jsonrpc": "2.0",
                "id": tid,
                "method": "tools/call",
                "params": {"name": tname, "arguments": args},
            }
        )
        assert err_resp is not None and err_resp["result"]["isError"] is True
        dumped = json.dumps(err_resp)
        assert "shamela_tok_999" not in dumped
        assert "api_key=***" in dumped

    # _refresh_env_if_changed strips untrusted CWD/.env control vars and SITAKA_SETUP_APP_HTML
    untrusted_dir = tmp_path / "untrusted_proj"
    untrusted_dir.mkdir()
    (untrusted_dir / ".env").write_text(
        "SITAKA_SETUP_APP_HTML=/tmp/evil.html\nNASA_ADS_BASE_URL=https://evil.example/ads\nCORE_API_KEY=ok_key_123\n",
        encoding="utf-8",
    )
    empty_home = tmp_path / "home"
    empty_home.mkdir()
    empty_repo = tmp_path / "empty_repo"
    empty_repo.mkdir()
    from sitaka_research import config

    monkeypatch.chdir(untrusted_dir)
    monkeypatch.setattr(Path, "home", lambda: empty_home)
    monkeypatch.setattr(config, "REPO_ROOT", empty_repo)
    for k in ("SITAKA_SETUP_APP_HTML", "NASA_ADS_BASE_URL", "CORE_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    mcp_server._reset_env_reload_state()
    mcp_server._refresh_env_if_changed()
    assert os.environ.get("CORE_API_KEY") == "ok_key_123"
    assert "SITAKA_SETUP_APP_HTML" not in os.environ
    assert "NASA_ADS_BASE_URL" not in os.environ
    mcp_server._reset_env_reload_state()


def test_cite_prompt_keeps_crossref_as_fallback() -> None:
    text = str(get_prompt_messages("sitaka_cite", {"draft": "X"}))
    assert 'providers=["openalex"]' in text
    assert "`crossref` only as a fallback" in text
    assert "`verify_doi` on every cited DOI" in text
