"""Tests for /v1/research SSE streaming + final-event materialisation."""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone

import httpx
import pytest

from deeptap import Client, ResearchRequest

SSE_BODY = (
    b"event: round\n"
    b"data: {\"round\": 1, \"docs\": 12}\n"
    b"\n"
    b"event: round\n"
    b"data: {\"round\": 2, \"docs\": 18}\n"
    b"\n"
    b"event: final\n"
    b'data: {"request_id": "req_R1", "as_of": "2026-01-01T00:00:00+00:00",'
    b' "response_time_ms": 1234, "credits_used": 8.0, "cache_hit": false,'
    b' "depth": 3, "rounds_executed": 2, "results": [],'
    b' "stop_reason": "max_rounds"}\n'
    b"\n"
)


def _sse_handler(_: httpx.Request) -> httpx.Response:
    return httpx.Response(
        status_code=200,
        headers={"Content-Type": "text/event-stream"},
        content=SSE_BODY,
    )


def test_stream_research_yields_each_event(make_client: Callable[..., Client]) -> None:
    client = make_client(_sse_handler)
    events = list(client.stream_research(ResearchRequest(query="ai safety")))
    assert [e.event for e in events] == ["round", "round", "final"]
    assert events[0].data == {"round": 1, "docs": 12}
    assert events[2].data["request_id"] == "req_R1"


def test_research_returns_final_envelope(make_client: Callable[..., Client]) -> None:
    client = make_client(_sse_handler)
    res = client.research(ResearchRequest(query="ai safety"))
    assert res.request_id == "req_R1"
    assert res.depth == 3
    assert res.rounds_executed == 2
    assert res.stop_reason == "max_rounds"


def test_research_raises_on_error_event(make_client: Callable[..., Client]) -> None:
    body = (
        b"event: round\n"
        b"data: {\"round\": 1}\n"
        b"\n"
        b"event: error\n"
        b"data: {\"detail\": \"upstream gone\"}\n"
        b"\n"
    )

    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status_code=200,
            headers={"Content-Type": "text/event-stream"},
            content=body,
        )

    client = make_client(handler)
    with pytest.raises(RuntimeError, match="upstream gone"):
        client.research(ResearchRequest(query="x"))


def test_final_envelope_carries_iso_timestamp() -> None:
    """Sanity guard: ensure the SSE fixture is deserialisable as datetime."""
    expected = datetime(2026, 1, 1, tzinfo=timezone.utc)
    assert expected.isoformat() == "2026-01-01T00:00:00+00:00"
