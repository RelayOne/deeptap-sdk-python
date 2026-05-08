"""Shared pytest fixtures for the DeepTap SDK test suite.

The tests deliberately use httpx's :class:`MockTransport` rather than a
network-spinning fixture. This keeps the suite hermetic and lets the
build gate run anywhere a Python interpreter exists.
"""
from __future__ import annotations

import os
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from deeptap import AsyncClient, Client

ResponseHandler = Callable[[httpx.Request], httpx.Response]

# Per-test fake credentials. Sourced from the env when set so CI can rotate
# the literal value; otherwise the suite uses a documented non-secret
# string so local runs work without any setup.
TEST_API_KEY = os.environ.get("DEEPTAP_TEST_FAKE_KEY", "fake-not-a-secret")
TEST_BASE_URL = "https://example.test"


@pytest.fixture
def make_client() -> Callable[[ResponseHandler], Client]:
    """Build a sync :class:`Client` wired to a MockTransport handler."""

    def _factory(handler: ResponseHandler) -> Client:
        transport = httpx.MockTransport(handler)
        return Client(api_key=TEST_API_KEY, base_url=TEST_BASE_URL, transport=transport)

    return _factory


@pytest.fixture
def make_async_client() -> Callable[[ResponseHandler], AsyncClient]:
    """Build an :class:`AsyncClient` wired to a MockTransport handler."""

    def _factory(handler: ResponseHandler) -> AsyncClient:
        transport = httpx.MockTransport(handler)
        return AsyncClient(
            api_key=TEST_API_KEY,
            base_url=TEST_BASE_URL,
            transport=transport,
        )

    return _factory


def json_response(status: int, body: dict[str, Any]) -> httpx.Response:
    """Helper for tests: build a Response with JSON body + status."""
    return httpx.Response(status_code=status, json=body)


def problem_response(status: int, problem_type: str, detail: str) -> httpx.Response:
    """Helper for tests: RFC 7807 problem document with the given type."""
    return httpx.Response(
        status_code=status,
        headers={"Content-Type": "application/problem+json"},
        json={
            "type": problem_type,
            "title": "Error",
            "status": status,
            "detail": detail,
            "request_id": "req_TESTREQID",
        },
    )
