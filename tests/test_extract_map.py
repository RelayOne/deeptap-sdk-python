"""Tests for the /v1/extract and /v1/map endpoints."""
from __future__ import annotations

import json
from collections.abc import Callable
from datetime import datetime, timezone

import httpx

from deeptap import Client, ExtractRequest, MapRequest

from .conftest import json_response


def _ok_extract_body() -> dict[str, object]:
    return {
        "request_id": "req_E1",
        "as_of": datetime(2026, 1, 1, tzinfo=timezone.utc).isoformat(),
        "response_time_ms": 80,
        "credits_used": 1.0,
        "cache_hit": False,
        "prompt_injection_score": 0.0,
        "results": [{"url": "https://example.com/a", "excerpt": "hello"}],
    }


def _ok_map_body() -> dict[str, object]:
    return {
        "request_id": "req_M1",
        "as_of": datetime(2026, 1, 1, tzinfo=timezone.utc).isoformat(),
        "response_time_ms": 100,
        "url": "https://example.com",
        "credits_used": 1.0,
        "results": ["https://example.com/a", "https://example.com/b"],
        "sources": {
            "robots_sitemap_urls": 1,
            "sitemap_urls": 5,
            "html_crawl_urls": 0,
            "pages_fetched": 6,
        },
        "dropped": 0,
        "truncated": False,
        "prompt_injection_score": 0.0,
    }


def test_extract_serialises_request(make_client: Callable[..., Client]) -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["body"] = json.loads(request.content.decode())
        return json_response(200, _ok_extract_body())

    client = make_client(handler)
    res = client.extract(ExtractRequest(urls=["https://example.com/a"], mode="excerpt"))
    assert captured["url"] == "https://example.test/v1/extract"
    assert captured["body"] == {"urls": ["https://example.com/a"], "mode": "excerpt"}
    assert res.results[0].excerpt == "hello"


def test_map_serialises_request(make_client: Callable[..., Client]) -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content.decode())
        return json_response(200, _ok_map_body())

    client = make_client(handler)
    res = client.map(MapRequest(url="https://example.com", limit=20, allow_external=False))
    assert captured["body"] == {
        "url": "https://example.com",
        "limit": 20,
        "allow_external": False,
    }
    assert len(res.results) == 2
    assert res.sources.pages_fetched == 6
