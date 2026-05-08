"""DeepTap Python SDK.

This package exposes a synchronous :class:`Client` and an asynchronous
:class:`AsyncClient` covering the canonical v1 surfaces:

  * ``POST /v1/search``        -- depth 1 / 2 web search
  * ``POST /v1/research``      -- depth 3 SSE-streamed deep research
  * ``POST /v1/extract``       -- per-URL content extraction
  * ``POST /v1/map``           -- site map / link graph
  * ``POST /v1/facts/query``   -- structured fact lookup
  * ``POST /v1/dmca/report``   -- DMCA takedown intake
  * ``GET  /.well-known/agent-card.json`` -- A2A agent card
  * ``POST /a2a/jsonrpc``      -- A2A JSON-RPC transport

Quickstart (see ``README.md`` for the full walkthrough)::

    from deeptap import Client

    client = Client(api_key=API_KEY)
    res = client.search(query="vector databases", depth=1)
    first_url = res.results[0].url
"""
from __future__ import annotations

from .async_client import AsyncClient
from .auth import AuthMode, BearerAuth, DPoPAuth, MTLSAuth
from .client import Client
from .errors import (
    APIError,
    AuthenticationError,
    BadRequestError,
    DeepTapError,
    NotFoundError,
    PaymentRequiredError,
    RateLimitedError,
    ServerError,
    UpstreamError,
)
from .types import (
    AgentCard,
    DMCAReport,
    DMCAReportResponse,
    Evidence,
    ExtractRequest,
    ExtractResponse,
    ExtractResult,
    Fact,
    FactsBulkExplanation,
    FactsBulkProvenance,
    FactsBulkRequest,
    FactsBulkResponse,
    FactsBulkResult,
    FactsBulkStats,
    FactsBulkSubject,
    FactsRequest,
    FactsResponse,
    MapRequest,
    MapResponse,
    RateLimitView,
    ResearchRequest,
    ResearchResponse,
    ResearchStreamEvent,
    SearchRequest,
    SearchResponse,
    SearchResult,
)

__version__ = "0.1.0"

__all__ = [
    "APIError",
    "AgentCard",
    "AsyncClient",
    "AuthMode",
    "AuthenticationError",
    "BadRequestError",
    "BearerAuth",
    "Client",
    "DMCAReport",
    "DMCAReportResponse",
    "DPoPAuth",
    "DeepTapError",
    "Evidence",
    "ExtractRequest",
    "ExtractResponse",
    "ExtractResult",
    "Fact",
    "FactsBulkExplanation",
    "FactsBulkProvenance",
    "FactsBulkRequest",
    "FactsBulkResponse",
    "FactsBulkResult",
    "FactsBulkStats",
    "FactsBulkSubject",
    "FactsRequest",
    "FactsResponse",
    "MTLSAuth",
    "MapRequest",
    "MapResponse",
    "NotFoundError",
    "PaymentRequiredError",
    "RateLimitView",
    "RateLimitedError",
    "ResearchRequest",
    "ResearchResponse",
    "ResearchStreamEvent",
    "SearchRequest",
    "SearchResponse",
    "SearchResult",
    "ServerError",
    "UpstreamError",
    "__version__",
]
