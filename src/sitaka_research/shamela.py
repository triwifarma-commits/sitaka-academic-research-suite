"""Async companion client for Maktabah al-Shamela Official Remote MCP (https://mcp.shamela.ws)."""

from __future__ import annotations

import json
from typing import Any, Optional, Sequence

import httpx

from .config import get_env, resolve_shamela_mcp_url
from .providers.http import build_user_agent, request_with_retry

SHAMELA_MCP_URL_DEFAULT = "https://mcp.shamela.ws"
VALID_DIFFICULTIES: tuple[str, ...] = ("easy", "medium", "hard")
VALID_FIELDS: tuple[str, ...] = ("body", "footnote", "title")


class ShamelaMCPError(RuntimeError):
    """Raised when the remote Shamela MCP server returns an HTTP, JSON-RPC, or tool error."""


def get_shamela_url() -> str:
    """Return configured Shamela Remote MCP endpoint URL (defaults to official https://mcp.shamela.ws)."""
    configured = get_env("SHAMELA_MCP_URL")
    return resolve_shamela_mcp_url(configured, default=SHAMELA_MCP_URL_DEFAULT)


def shamela_page_url(book_id: int, page_id: int) -> str:
    """Return canonical clickable Shamela web URL for a verified book page."""
    return f"https://shamela.ws/book/{book_id}/{page_id}"


def _clean_str_list(values: Optional[Sequence[str]]) -> list[str]:
    if not values:
        return []
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in values:
        text = str(raw or "").strip()
        if text and text not in seen:
            seen.add(text)
            cleaned.append(text)
    return cleaned


def _clean_int_list(values: Optional[Sequence[int]], *, name: str) -> list[int]:
    if not values:
        return []
    cleaned: list[int] = []
    seen: set[int] = set()
    for raw in values:
        if isinstance(raw, bool) or not isinstance(raw, int) or raw <= 0:
            raise ValueError(f"Parameter '{name}' must contain positive integers.")
        if raw not in seen:
            seen.add(raw)
            cleaned.append(raw)
    return cleaned


def _parse_jsonrpc_response(resp: httpx.Response) -> dict[str, Any]:
    """Decode a JSON-RPC 2.0 response from either application/json or text/event-stream."""
    content_type = (resp.headers.get("content-type") or "").lower()
    body = resp.text.strip()
    if not body:
        raise ShamelaMCPError("Empty response from Shamela MCP server.")

    if "text/event-stream" in content_type or body.startswith("event:") or body.startswith("data:"):
        data_lines: list[str] = []
        for line in body.splitlines():
            if line.startswith("data:"):
                chunk = line[5:].strip()
                if chunk and chunk != "[DONE]":
                    data_lines.append(chunk)
        for candidate in reversed(data_lines):
            try:
                parsed = json.loads(candidate)
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                continue
        raise ShamelaMCPError("Could not parse JSON-RPC payload from Shamela SSE stream.")

    try:
        parsed = resp.json()
    except json.JSONDecodeError as exc:
        raise ShamelaMCPError(f"Invalid JSON from Shamela MCP server: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ShamelaMCPError("Unexpected non-object JSON-RPC response from Shamela MCP server.")
    return parsed


def _extract_tool_payload(rpc_data: dict[str, Any]) -> Any:
    """Extract and parse structured JSON or text content from an MCP tools/call result."""
    if "error" in rpc_data and rpc_data["error"]:
        err = rpc_data["error"]
        if isinstance(err, dict):
            msg = err.get("message") or json.dumps(err, ensure_ascii=False)
        else:
            msg = str(err)
        raise ShamelaMCPError(f"Shamela MCP JSON-RPC error: {msg}")

    result = rpc_data.get("result")
    if not isinstance(result, dict):
        raise ShamelaMCPError("Missing 'result' object in Shamela MCP response.")

    content = result.get("content")
    text_parts: list[str] = []
    if isinstance(content, list):
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                text_parts.append(str(item.get("text") or ""))
    joined = "\n".join(p for p in text_parts if p).strip()

    if result.get("isError"):
        raise ShamelaMCPError(joined or "Shamela MCP tool returned isError=true.")

    if "structuredContent" in result and result["structuredContent"] is not None:
        return result["structuredContent"]

    if not joined:
        return {}
    try:
        return json.loads(joined)
    except json.JSONDecodeError:
        return {"text": joined}


async def _call_shamela_tool(
    tool_name: str,
    arguments: dict[str, Any],
    *,
    client: Optional[httpx.AsyncClient] = None,
    endpoint: Optional[str] = None,
    timeout: float = 25.0,
) -> Any:
    """Invoke a remote tool on the stateless Streamable HTTP Shamela MCP server."""
    url = (
        resolve_shamela_mcp_url(endpoint, default=SHAMELA_MCP_URL_DEFAULT)
        if endpoint is not None and endpoint.strip()
        else get_shamela_url()
    )
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {
            "name": tool_name,
            "arguments": arguments,
        },
    }
    headers = {
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
        "User-Agent": build_user_agent(extra="ShamelaMCP"),
    }

    async def _execute(http_client: httpx.AsyncClient) -> Any:
        resp = await request_with_retry(
            http_client,
            url,
            method="POST",
            json_body=payload,
            headers=headers,
            timeout=timeout,
            max_retries=2,
            raise_for_status=False,
        )
        if resp.status_code >= 400:
            raise ShamelaMCPError(
                f"Shamela MCP HTTP {resp.status_code}: {resp.text[:300].strip() or 'request failed'}"
            )
        rpc_data = _parse_jsonrpc_response(resp)
        return _extract_tool_payload(rpc_data)

    if client is not None:
        return await _execute(client)

    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as owned_client:
        return await _execute(owned_client)


async def search_shamela(
    keywords: Sequence[str] | str,
    *,
    difficulty: str = "medium",
    author_queries: Optional[Sequence[str]] = None,
    book_queries: Optional[Sequence[str]] = None,
    category_ids: Optional[Sequence[int]] = None,
    field: Optional[str] = None,
    cursor: Optional[str] = None,
    client: Optional[httpx.AsyncClient] = None,
    endpoint: Optional[str] = None,
) -> dict[str, Any]:
    """Search 8,000+ classical Arabic & Islamic texts via Shamela's `shamela_find` MCP tool."""
    kw_list = _clean_str_list([keywords] if isinstance(keywords, str) else keywords)
    if not kw_list:
        raise ValueError("Parameter 'keywords' must contain at least one non-empty phrase.")
    if difficulty not in VALID_DIFFICULTIES:
        raise ValueError(f"Parameter 'difficulty' must be one of {VALID_DIFFICULTIES}.")
    if field is not None and field not in VALID_FIELDS:
        raise ValueError(f"Parameter 'field' must be one of {VALID_FIELDS}.")

    args: dict[str, Any] = {
        "keywords": kw_list,
        "difficulty": difficulty,
    }
    if cleaned_authors := _clean_str_list(author_queries):
        args["author_queries"] = cleaned_authors
    if cleaned_books := _clean_str_list(book_queries):
        args["book_queries"] = cleaned_books
    if cleaned_cats := _clean_int_list(category_ids, name="category_ids"):
        args["category_ids"] = cleaned_cats
    if field is not None:
        args["field"] = field
    if cursor and cursor.strip():
        args["cursor"] = cursor.strip()

    resolved_url = (endpoint or get_shamela_url()).strip()
    raw = await _call_shamela_tool("shamela_find", args, client=client, endpoint=resolved_url)
    data = raw if isinstance(raw, dict) else {"raw": raw}
    return {
        "source": "shamela",
        "endpoint": resolved_url,
        "keywords": kw_list,
        "difficulty": difficulty,
        "layers": data.get("layers", []),
        "evidence": data.get("evidence", {}),
        "next_cursor": data.get("next_cursor"),
        "notice": data.get("notice"),
    }


async def search_shamela_scoped(
    *,
    query: Optional[str] = None,
    queries: Optional[Sequence[str]] = None,
    difficulty: str = "medium",
    book_ids: Optional[Sequence[int]] = None,
    book_names: Optional[Sequence[str]] = None,
    author_ids: Optional[Sequence[int]] = None,
    author_names: Optional[Sequence[str]] = None,
    category_ids: Optional[Sequence[int]] = None,
    date_from: Optional[int] = None,
    date_to: Optional[int] = None,
    exclude_phrases: Optional[Sequence[str]] = None,
    limit: Optional[int] = None,
    cursor: Optional[str] = None,
    client: Optional[httpx.AsyncClient] = None,
    endpoint: Optional[str] = None,
) -> dict[str, Any]:
    """Run a scoped follow-up search via Shamela's `shamela_find_scoped` MCP tool."""
    if difficulty not in VALID_DIFFICULTIES:
        raise ValueError(f"Parameter 'difficulty' must be one of {VALID_DIFFICULTIES}.")

    args: dict[str, Any] = {"difficulty": difficulty}
    if query and query.strip():
        args["query"] = query.strip()
    if cleaned_queries := _clean_str_list(queries):
        args["queries"] = cleaned_queries
    if "query" not in args and "queries" not in args:
        raise ValueError("Provide either 'query' or 'queries' for scoped Shamela search.")
    if cleaned_book_ids := _clean_int_list(book_ids, name="book_ids"):
        args["book_ids"] = cleaned_book_ids
    if cleaned_book_names := _clean_str_list(book_names):
        args["book_names"] = cleaned_book_names
    if cleaned_author_ids := _clean_int_list(author_ids, name="author_ids"):
        args["author_ids"] = cleaned_author_ids
    if cleaned_author_names := _clean_str_list(author_names):
        args["author_names"] = cleaned_author_names
    if cleaned_cats := _clean_int_list(category_ids, name="category_ids"):
        args["category_ids"] = cleaned_cats
    if date_from is not None:
        args["date_from"] = date_from
    if date_to is not None:
        args["date_to"] = date_to
    if cleaned_excludes := _clean_str_list(exclude_phrases):
        args["exclude_phrases"] = cleaned_excludes
    if limit is not None:
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("Parameter 'limit' must be a positive integer.")
        args["limit"] = limit
    if cursor and cursor.strip():
        args["cursor"] = cursor.strip()

    resolved_url = (endpoint or get_shamela_url()).strip()
    raw = await _call_shamela_tool("shamela_find_scoped", args, client=client, endpoint=resolved_url)
    return {
        "source": "shamela",
        "endpoint": resolved_url,
        "result": raw,
    }


async def open_shamela_page(
    book_id: int,
    page_id: int,
    *,
    max_chars: Optional[int] = None,
    cursor: Optional[str] = None,
    field: Optional[str] = None,
    client: Optional[httpx.AsyncClient] = None,
    endpoint: Optional[str] = None,
) -> dict[str, Any]:
    """Open a specific Shamela book page via `shamela_open` and return text + verified URL."""
    if isinstance(book_id, bool) or not isinstance(book_id, int) or book_id <= 0:
        raise ValueError("Parameter 'book_id' must be a positive integer.")
    if isinstance(page_id, bool) or not isinstance(page_id, int) or page_id <= 0:
        raise ValueError("Parameter 'page_id' must be a positive integer.")
    if max_chars is not None and (isinstance(max_chars, bool) or not isinstance(max_chars, int) or max_chars < 100):
        raise ValueError("Parameter 'max_chars' must be an integer >= 100.")
    if field is not None and field not in VALID_FIELDS:
        raise ValueError(f"Parameter 'field' must be one of {VALID_FIELDS}.")

    args: dict[str, Any] = {"book_id": book_id, "page_id": page_id}
    if max_chars is not None:
        args["max_chars"] = max_chars
    if cursor and cursor.strip():
        args["cursor"] = cursor.strip()
    if field is not None:
        args["field"] = field

    resolved_url = (endpoint or get_shamela_url()).strip()
    raw = await _call_shamela_tool("shamela_open", args, client=client, endpoint=resolved_url)
    return {
        "source": "shamela",
        "endpoint": resolved_url,
        "book_id": book_id,
        "page_id": page_id,
        "url": shamela_page_url(book_id, page_id),
        "page": raw,
    }


async def open_shamela_pages(
    pages: Sequence[dict[str, int]],
    *,
    context: Optional[int] = None,
    max_total_chars: Optional[int] = None,
    client: Optional[httpx.AsyncClient] = None,
    endpoint: Optional[str] = None,
) -> dict[str, Any]:
    """Open multiple Shamela pages in one call via `shamela_open_many`."""
    normalized_pages: list[dict[str, int]] = []
    for entry in pages:
        if not isinstance(entry, dict):
            raise ValueError("Each item in 'pages' must be an object with 'book_id' and 'page_id'.")
        bid = entry.get("book_id")
        pid = entry.get("page_id")
        if isinstance(bid, bool) or not isinstance(bid, int) or bid <= 0:
            raise ValueError("Each page 'book_id' must be a positive integer.")
        if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0:
            raise ValueError("Each page 'page_id' must be a positive integer.")
        normalized_pages.append({"book_id": bid, "page_id": pid})
    if not normalized_pages:
        raise ValueError("Parameter 'pages' must be a non-empty list.")

    args: dict[str, Any] = {"pages": normalized_pages}
    if context is not None:
        args["context"] = context
    if max_total_chars is not None:
        args["max_total_chars"] = max_total_chars

    resolved_url = (endpoint or get_shamela_url()).strip()
    raw = await _call_shamela_tool("shamela_open_many", args, client=client, endpoint=resolved_url)
    return {
        "source": "shamela",
        "endpoint": resolved_url,
        "pages": raw,
    }
