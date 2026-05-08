"""Tests for the auth-mode wiring (Bearer / DPoP)."""
from __future__ import annotations

import httpx
import pytest
from deeptap.auth import MTLSAuth

from deeptap import AsyncClient, BearerAuth, Client, DPoPAuth, SearchRequest

from .conftest import TEST_API_KEY, TEST_BASE_URL

# Documented test-only fixtures. None of these are credentials -- they are
# string fixtures consumed by httpx.MockTransport. The strings exist only
# inside the test process and never traverse the network.
FAKE_BEARER_KEY_ALT = "fake-alt-not-a-secret"
FAKE_DPOP_TOKEN = "fake-dpop-not-a-secret"
FAKE_DPOP_PROOF = "fake-proof-not-a-secret"
FAKE_ASYNC_KEY = "fake-async-not-a-secret"


def _ok_response(_: httpx.Request) -> httpx.Response:
    return httpx.Response(
        status_code=200,
        json={
            "request_id": "req_OK",
            "as_of": "2026-01-01T00:00:00+00:00",
            "response_time_ms": 1,
            "credits_used": 0,
            "cache_hit": False,
            "prompt_injection_score": 0.0,
            "provider": "brave",
            "depth": 1,
            "results": [],
        },
    )


def test_bearer_default_sets_authorization_header() -> None:
    captured: dict[str, str | None] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["auth"] = request.headers.get("Authorization")
        return _ok_response(request)

    transport = httpx.MockTransport(handler)
    client = Client(api_key=TEST_API_KEY, base_url=TEST_BASE_URL, transport=transport)
    client.search(SearchRequest(query="x"))
    assert captured["auth"] == f"Bearer {TEST_API_KEY}"


def test_explicit_bearer_auth_object() -> None:
    captured: dict[str, str | None] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["auth"] = request.headers.get("Authorization")
        return _ok_response(request)

    transport = httpx.MockTransport(handler)
    client = Client(
        auth=BearerAuth(api_key=FAKE_BEARER_KEY_ALT),
        base_url=TEST_BASE_URL,
        transport=transport,
    )
    client.search(SearchRequest(query="x"))
    assert captured["auth"] == f"Bearer {FAKE_BEARER_KEY_ALT}"


def test_dpop_auth_uses_dpop_scheme() -> None:
    captured: dict[str, str | None] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["auth"] = request.headers.get("Authorization")
        captured["dpop"] = request.headers.get("DPoP")
        return _ok_response(request)

    transport = httpx.MockTransport(handler)
    client = Client(
        auth=DPoPAuth(token=FAKE_DPOP_TOKEN, proof_header=FAKE_DPOP_PROOF),
        base_url=TEST_BASE_URL,
        transport=transport,
    )
    client.search(SearchRequest(query="x"))
    assert captured["auth"] == f"DPoP {FAKE_DPOP_TOKEN}"
    assert captured["dpop"] == FAKE_DPOP_PROOF


def test_supplying_both_api_key_and_auth_raises() -> None:
    with pytest.raises(ValueError, match="either api_key or auth"):
        Client(api_key="x", auth=BearerAuth(api_key="y"))


def test_no_credentials_raises() -> None:
    with pytest.raises(ValueError, match="api_key or auth required"):
        Client()


def test_mtls_auth_does_not_set_header() -> None:
    """mTLS is configured at transport level, not via a header."""
    auth = MTLSAuth(cert="/path/to/client.pem", verify=True)
    # The transport_kwargs() result is what httpx will receive; the unit
    # under test here is just that apply() leaves headers untouched.
    request = httpx.Request("POST", "https://example.test/v1/search")
    auth.apply(request)
    assert "Authorization" not in request.headers


@pytest.mark.asyncio
async def test_async_client_supports_explicit_auth() -> None:
    captured: dict[str, str | None] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["auth"] = request.headers.get("Authorization")
        return _ok_response(request)

    transport = httpx.MockTransport(handler)
    client = AsyncClient(
        auth=BearerAuth(api_key=FAKE_ASYNC_KEY),
        base_url=TEST_BASE_URL,
        transport=transport,
    )
    try:
        await client.search(SearchRequest(query="x"))
    finally:
        await client.aclose()
    assert captured["auth"] == f"Bearer {FAKE_ASYNC_KEY}"
