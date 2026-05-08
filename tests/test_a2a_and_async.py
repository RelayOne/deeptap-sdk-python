"""Tests for the A2A surface + the async client mirror."""
from __future__ import annotations

import json
from collections.abc import Callable
from datetime import datetime, timezone

import httpx
import pytest
from deeptap.types import A2ARequest

from deeptap import AsyncClient, Client, SearchRequest

from .conftest import TEST_API_KEY, TEST_BASE_URL, json_response


def _agent_card_body() -> dict[str, object]:
    return {
        "name": "DeepTap",
        "description": "DeepTap research agent",
        "version": "1.0.0",
        "url": "https://api.deeptap.ai",
        "skills": [{"id": "search", "name": "Search"}],
    }


def _ok_search_body() -> dict[str, object]:
    return {
        "request_id": "req_OK",
        "as_of": datetime(2026, 1, 1, tzinfo=timezone.utc).isoformat(),
        "response_time_ms": 42,
        "credits_used": 1.0,
        "cache_hit": False,
        "prompt_injection_score": 0.0,
        "provider": "brave",
        "depth": 1,
        "results": [],
    }


def test_agent_card_get(make_client: Callable[..., Client]) -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["method"] = request.method
        return json_response(200, _agent_card_body())

    client = make_client(handler)
    card = client.agent_card()
    assert captured["method"] == "GET"
    assert captured["url"].endswith("/.well-known/agent-card.json")
    assert card.name == "DeepTap"


def test_a2a_jsonrpc_envelope(make_client: Callable[..., Client]) -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content.decode())
        return json_response(
            200,
            {"jsonrpc": "2.0", "id": "1", "result": {"ok": True}},
        )

    client = make_client(handler)
    res = client.a2a_jsonrpc(A2ARequest(method="tasks/send", params={"foo": 1}, id="1"))
    assert captured["body"] == {
        "jsonrpc": "2.0",
        "method": "tasks/send",
        "params": {"foo": 1},
        "id": "1",
    }
    assert res.result == {"ok": True}


@pytest.mark.asyncio
async def test_async_search_round_trip() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        return json_response(200, _ok_search_body())

    transport = httpx.MockTransport(handler)
    client = AsyncClient(
        api_key=TEST_API_KEY,
        base_url=TEST_BASE_URL,
        transport=transport,
    )
    try:
        res = await client.search(SearchRequest(query="ai"))
    finally:
        await client.aclose()
    assert captured["url"] == "https://example.test/v1/search"
    assert res.depth == 1
