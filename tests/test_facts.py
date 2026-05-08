"""Tests for ``Client.facts`` and the underlying request validation."""
from __future__ import annotations

import json
from collections.abc import Callable
from datetime import datetime, timezone

import httpx
import pytest

from deeptap import Client, FactsRequest

from .conftest import json_response


def _ok_facts_body() -> dict[str, object]:
    return {
        "request_id": "req_F1",
        "as_of": datetime(2026, 1, 1, tzinfo=timezone.utc).isoformat(),
        "response_time_ms": 11,
        "credits_used": 0.1,
        "cache_hit": True,
        "prompt_injection_score": None,
        "facts": [
            {
                "id": "11111111-1111-1111-1111-111111111111",
                "subject_text": "Python",
                "predicate": "released",
                "object_text": "1991",
                "confidence_base": 0.95,
                "effective_confidence": 0.93,
                "last_confirmed_at": datetime(2026, 1, 1, tzinfo=timezone.utc).isoformat(),
                "evidence_count": 3,
                "conflict_flag": False,
            }
        ],
    }


def test_facts_requires_subject_or_qid(make_client: Callable[..., Client]) -> None:
    client = make_client(lambda _: json_response(200, _ok_facts_body()))
    with pytest.raises(ValueError, match="subject"):
        client.facts(FactsRequest())


def test_facts_happy_path(make_client: Callable[..., Client]) -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["body"] = json.loads(request.content.decode())
        return json_response(200, _ok_facts_body())

    client = make_client(handler)
    res = client.facts(FactsRequest(subject="Python", include_evidence=False))
    assert captured["url"] == "https://example.test/v1/facts/query"
    assert captured["body"] == {"subject": "Python", "include_evidence": False}
    assert res.cache_hit is True
    assert len(res.facts) == 1
    assert res.facts[0].subject_text == "Python"


def test_facts_passes_qid_only(make_client: Callable[..., Client]) -> None:
    seen_body: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen_body.update(json.loads(request.content.decode()))
        return json_response(200, _ok_facts_body())

    client = make_client(handler)
    client.facts(FactsRequest(subject_qid="Q123"))
    assert seen_body == {"subject_qid": "Q123"}
