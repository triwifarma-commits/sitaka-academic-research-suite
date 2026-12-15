"""Unit tests for the Shamela Official Remote MCP companion client and CLI."""

from __future__ import annotations

import json

import httpx
import pytest

from sitaka_research import cli, shamela


def _make_mock_client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


@pytest.mark.asyncio
async def test_search_shamela_parses_json_response() -> None:
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["body"] = json.loads(request.content.decode("utf-8"))
        tool_text = json.dumps(
            {
                "layers": [{"tier": "main", "books": [{"book_id": 10641, "title": "النحو الوافي"}]}],
                "evidence": {
                    "sources": [
                        {
                            "book_id": 10641,
                            "page_id": 2424,
                            "book_title": "النحو الوافي",
                            "citation": {"markdown": "([ص ٤٩٧](https://shamela.ws/book/10641/2424))"},
                        }
                    ]
                },
                "next_cursor": "cur-2",
                "notice": "Answer only from sources.",
            },
            ensure_ascii=False,
        )
        return httpx.Response(
            200,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "result": {
                    "isError": False,
                    "content": [{"type": "text", "text": tool_text}],
                },
            },
        )

    async with _make_mock_client(handler) as client:
        res = await shamela.search_shamela(
            ["المطلق والمقيد"],
            difficulty="easy",
            author_queries=["عباس حسن"],
            category_ids=[11],
            client=client,
        )

    assert captured["url"] == shamela.SHAMELA_MCP_URL_DEFAULT
    assert captured["body"]["method"] == "tools/call"
    assert captured["body"]["params"]["name"] == "shamela_find"
    assert captured["body"]["params"]["arguments"]["keywords"] == ["المطلق والمقيد"]
    assert captured["body"]["params"]["arguments"]["difficulty"] == "easy"
    assert captured["body"]["params"]["arguments"]["author_queries"] == ["عباس حسن"]
    assert captured["body"]["params"]["arguments"]["category_ids"] == [11]
    assert res["source"] == "shamela"
    assert res["next_cursor"] == "cur-2"
    assert len(res["evidence"]["sources"]) == 1


@pytest.mark.asyncio
async def test_open_shamela_page_supports_sse_response_and_canonical_url() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "result": {
                "isError": False,
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps({"book_id": 10641, "page_id": 2424, "text": "نص الصفحة"}, ensure_ascii=False),
                    }
                ],
            },
        }
        sse_body = f"event: message\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=sse_body.encode("utf-8"))

    async with _make_mock_client(handler) as client:
        res = await shamela.open_shamela_page(10641, 2424, max_chars=2000, client=client)

    assert res["book_id"] == 10641
    assert res["page_id"] == 2424
    assert res["url"] == "https://shamela.ws/book/10641/2424"
    assert res["page"]["text"] == "نص الصفحة"


@pytest.mark.asyncio
async def test_shamela_error_handling_and_validation() -> None:
    with pytest.raises(ValueError, match="keywords"):
        await shamela.search_shamela([])
    with pytest.raises(ValueError, match="difficulty"):
        await shamela.search_shamela(["فقه"], difficulty="extreme")
    with pytest.raises(ValueError, match="book_id"):
        await shamela.open_shamela_page(0, 1)

    def err_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"jsonrpc": "2.0", "id": 1, "error": {"code": -32602, "message": "Invalid params"}},
        )

    async with _make_mock_client(err_handler) as client:
        with pytest.raises(shamela.ShamelaMCPError, match="Invalid params"):
            await shamela.search_shamela(["فقه"], client=client)


def test_cli_shamela_search_and_open_json(monkeypatch, capsys) -> None:
    async def fake_search(keywords, **kwargs):
        return {
            "source": "shamela",
            "endpoint": shamela.SHAMELA_MCP_URL_DEFAULT,
            "keywords": list(keywords),
            "difficulty": kwargs.get("difficulty", "medium"),
            "layers": [],
            "evidence": {"sources": []},
            "next_cursor": None,
            "notice": None,
        }

    async def fake_open(book_id, page_id, **kwargs):
        return {
            "source": "shamela",
            "endpoint": shamela.SHAMELA_MCP_URL_DEFAULT,
            "book_id": book_id,
            "page_id": page_id,
            "url": shamela.shamela_page_url(book_id, page_id),
            "page": {"text": "مثال"},
        }

    monkeypatch.setattr(cli, "search_shamela", fake_search)
    monkeypatch.setattr(cli, "open_shamela_page", fake_open)

    assert cli.main(["shamela", "المطلق والمقيد", "--difficulty", "easy", "--json"]) == 0
    out_search = json.loads(capsys.readouterr().out)
    assert out_search["keywords"] == ["المطلق والمقيد"]
    assert out_search["difficulty"] == "easy"

    assert cli.main(["shamela", "--open", "10641", "2424", "--json"]) == 0
    out_open = json.loads(capsys.readouterr().out)
    assert out_open["url"] == "https://shamela.ws/book/10641/2424"


@pytest.mark.asyncio
async def test_shamela_url_rejects_untrusted_or_private_endpoints(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SITAKA_ALLOW_CUSTOM_ENDPOINTS", raising=False)
    for bad_endpoint in (
        "http://mcp.shamela.ws",
        "https://127.0.0.1/mcp",
        "https://169.254.169.254/latest/meta-data",
        "https://untrusted-mirror.invalid/mcp",
    ):
        monkeypatch.setenv("SHAMELA_MCP_URL", bad_endpoint)
        with pytest.raises(ValueError):
            shamela.get_shamela_url()
        with pytest.raises(ValueError):
            await shamela.search_shamela(["فقه"], endpoint=bad_endpoint)

    monkeypatch.setenv("SHAMELA_MCP_URL", "https://mcp.shamela.ws")
    assert shamela.get_shamela_url() == "https://mcp.shamela.ws"
