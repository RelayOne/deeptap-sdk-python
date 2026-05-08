"""Tests for Client.facts_bulk and AsyncClient.facts_bulk (S25 rapid path)."""
from __future__ import annotations

import json
from collections.abc import Callable
from datetime import datetime, timezone

import httpx
import pytest

from deeptap import (
    AsyncClient,
    Client,
    FactsBulkRequest,
    FactsBulkSubject,
)

from .conftest import json_response


def _ok_bulk_body() -> dict[str, object]:
    return {
        "request_id": "req_BULK1",
        "as_of": datetime(2026, 1, 1, tzinfo=timezone.utc).isoformat(),
        "response_time_ms": 12,
        "credits_used": 0.10,
        "cache_hit": "mixed",
        "prompt_injection_score": None,
        "results": [
            {
                "subject_entity_id": "Q1",
                "predicate": "released",
                "object_text": "1991",
                "effective_confidence": 0.93,
                "fact_type": "permanent",
                "last_confirmed_at": datetime(2026, 1, 1, tzinfo=timezone.utc).isoformat(),
                "cache_hit": True,
            },
            {
                "subject_entity_id": "Q2",
                "predicate": "ceo",
                "object_text": None,
                "effective_confidence": None,
                "cache_hit": False,
            },
        ],
        "stats": {
            "cache_lookup_ms": 1,
            "db_lookup_ms": 7,
            "provenance_ms": 2,
            "total_ms": 10,
        },
    }


def test_facts_bulk_requires_at_least_one_subject(
    make_client: Callable[..., Client],
) -> None:
    client = make_client(lambda _: json_response(200, _ok_bulk_body()))
    with pytest.raises(ValueError, match="at least one subject"):
        client.facts_bulk(FactsBulkRequest(subjects=[]))


def test_facts_bulk_rejects_more_than_100_subjects(
    make_client: Callable[..., Client],
) -> None:
    client = make_client(lambda _: json_response(200, _ok_bulk_body()))
    too_many = [
        FactsBulkSubject(entity_id=f"Q{i}", predicate="p") for i in range(101)
    ]
    with pytest.raises(ValueError, match="at most 100"):
        client.facts_bulk(FactsBulkRequest(subjects=too_many))


def test_facts_bulk_happy_path(make_client: Callable[..., Client]) -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["body"] = json.loads(request.content.decode())
        return json_response(200, _ok_bulk_body())

    client = make_client(handler)
    res = client.facts_bulk(
        FactsBulkRequest(
            subjects=[
                FactsBulkSubject(entity_id="Q1", predicate="released"),
                FactsBulkSubject(entity_id="Q2", predicate="ceo"),
            ],
            include_provenance=False,
        )
    )
    assert captured["url"] == "https://example.test/v1/facts/bulk-query"
    assert isinstance(captured["body"], dict)
    assert captured["body"]["subjects"] == [
        {"entity_id": "Q1", "predicate": "released"},
        {"entity_id": "Q2", "predicate": "ceo"},
    ]
    assert captured["body"]["include_provenance"] is False
    assert res.cache_hit == "mixed"
    assert len(res.results) == 2
    assert res.results[0].effective_confidence == 0.93
    assert res.results[1].effective_confidence is None
    assert res.stats is not None
    assert res.stats.total_ms == 10


@pytest.mark.asyncio
async def test_async_facts_bulk_round_trip(
    make_async_client: Callable[..., AsyncClient],
) -> None:
    seen_url: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen_url["url"] = str(request.url)
        return json_response(200, _ok_bulk_body())

    client = make_async_client(handler)
    try:
        res = await client.facts_bulk(
            FactsBulkRequest(
                subjects=[FactsBulkSubject(entity_id="Q1", predicate="released")],
            )
        )
    finally:
        await client.aclose()
    assert seen_url["url"] == "https://example.test/v1/facts/bulk-query"
    assert res.cache_hit == "mixed"
