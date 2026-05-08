"""Tests for /v1/dmca/report and /v1/dmca/counter-notice."""
from __future__ import annotations

import json
from collections.abc import Callable
from datetime import datetime, timezone

import httpx
from deeptap.types import DMCACounterNotice

from deeptap import Client, DMCAReport

from .conftest import json_response


def _ok_dmca_intake() -> dict[str, object]:
    return {
        "dmca_request_id": "dmca_TEST",
        "status": "received",
        "expected_action_within": "10d",
    }


def _ok_counter_notice() -> dict[str, object]:
    return {
        "counter_notice_id": "cn_TEST",
        "reinstate_at": datetime(2026, 5, 1, tzinfo=timezone.utc).isoformat(),
    }


def _sample_report() -> DMCAReport:
    return DMCAReport(
        requester_name="Alice Author",
        requester_email="alice@example.com",
        requester_address="1 Main St",
        requester_phone="+1-555-0100",
        sworn_statement=True,
        good_faith_statement=True,
        original_work="https://example.com/original",
        urls=["https://example.com/copy"],
    )


def test_report_dmca_round_trip(make_client: Callable[..., Client]) -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["idem"] = request.headers.get("Idempotency-Key")
        captured["body"] = json.loads(request.content.decode())
        return json_response(200, _ok_dmca_intake())

    client = make_client(handler)
    res = client.report_dmca(_sample_report(), idempotency_key="dmca-1")
    assert captured["url"] == "https://example.test/v1/dmca/report"
    assert captured["idem"] == "dmca-1"
    assert isinstance(captured["body"], dict) and captured["body"]["urls"] == [
        "https://example.com/copy"
    ]
    assert res.dmca_request_id == "dmca_TEST"
    assert res.status == "received"


def test_counter_notice_round_trip(make_client: Callable[..., Client]) -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["body"] = json.loads(request.content.decode())
        return json_response(200, _ok_counter_notice())

    client = make_client(handler)
    notice = DMCACounterNotice(
        dmca_request_id="dmca_TEST",
        token="tok_xyz",
        submitter_name="Bob",
        submitter_email="bob@example.com",
        submitter_address="2 Side St",
        consent_to_jurisdiction=True,
        sworn_statement=True,
        original_url_set=["https://example.com/copy"],
    )
    res = client.submit_dmca_counter_notice(notice)
    assert captured["url"] == "https://example.test/v1/dmca/counter-notice"
    assert res.counter_notice_id == "cn_TEST"
