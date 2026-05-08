"""Tests for ``Client.search`` -- happy path, error mapping, and headers."""
from __future__ import annotations

import json
from collections.abc import Callable
from datetime import datetime, timezone

import httpx
import pytest

from deeptap import (
    AuthenticationError,
    BadRequestError,
    Client,
    RateLimitedError,
    SearchRequest,
    UpstreamError,
)

from .conftest import json_response, problem_response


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
        "results": [
            {"url": "https://example.com/a", "title": "A", "snippet": "..."},
            {"url": "https://example.com/b", "title": "B", "snippet": "..."},
        ],
    }


def test_search_happy_path(make_client: Callable[..., Client]) -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["method"] = request.method
        captured["auth"] = request.headers.get("Authorization")
        captured["body"] = json.loads(request.content.decode())
        return json_response(200, _ok_search_body())

    client = make_client(handler)
    res = client.search(SearchRequest(query="vector dbs", depth=1, count=2))

    assert captured["method"] == "POST"
    assert captured["url"] == "https://example.test/v1/search"
    assert isinstance(captured["auth"], str) and captured["auth"].startswith("Bearer ")
    assert captured["body"] == {"query": "vector dbs", "depth": 1, "count": 2}
    assert res.provider == "brave"
    assert len(res.results) == 2
    assert res.results[0].url == "https://example.com/a"


def test_search_query_convenience(make_client: Callable[..., Client]) -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return json_response(200, _ok_search_body())

    client = make_client(handler)
    res = client.search_query("ai", depth=1, count=5)
    assert res.depth == 1


def test_search_query_rejects_depth_3(make_client: Callable[..., Client]) -> None:
    """Depth-3 is the /v1/research endpoint -- the convenience helper
    must reject it rather than pass through to /v1/search where the
    server would 400 anyway.
    """
    client = make_client(lambda _: json_response(200, _ok_search_body()))
    with pytest.raises(ValueError):
        client.search_query("foo", depth=3)


def test_search_400_maps_to_bad_request(make_client: Callable[..., Client]) -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return problem_response(400, "invalid_request", "query is empty")

    client = make_client(handler)
    with pytest.raises(BadRequestError) as exc_info:
        client.search(SearchRequest(query="x"))
    err = exc_info.value
    assert err.status_code == 400
    assert err.problem_type == "invalid_request"
    assert err.request_id == "req_TESTREQID"


def test_search_401_maps_to_auth_error(make_client: Callable[..., Client]) -> None:
    client = make_client(lambda _: problem_response(401, "unauthorized", "bad key"))
    with pytest.raises(AuthenticationError):
        client.search(SearchRequest(query="x"))


def test_search_429_carries_retry_after(make_client: Callable[..., Client]) -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status_code=429,
            headers={"Retry-After": "12.5", "Content-Type": "application/problem+json"},
            json={"type": "rate_limited", "detail": "slow down"},
        )

    client = make_client(handler)
    with pytest.raises(RateLimitedError) as exc_info:
        client.search(SearchRequest(query="x"))
    assert exc_info.value.retry_after == 12.5


def test_search_502_maps_to_upstream(make_client: Callable[..., Client]) -> None:
    client = make_client(lambda _: problem_response(502, "upstream_error", "brave down"))
    with pytest.raises(UpstreamError):
        client.search(SearchRequest(query="x"))
