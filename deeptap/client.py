"""Synchronous DeepTap client backed by httpx.

The sync client is intended for scripts, notebooks, and the inside of
Python tasks that already manage their own concurrency. For asyncio
applications, use :class:`deeptap.AsyncClient` instead -- the public API
mirrors this one method-for-method.
"""
from __future__ import annotations

import json
from collections.abc import Iterator, Mapping
from types import TracebackType
from typing import Any

import httpx

from ._transport import (
    DEFAULT_BASE_URL,
    DEFAULT_TIMEOUT_SECONDS,
    DEFAULT_USER_AGENT,
    build_headers,
    coerce_request_error,
    raise_for_status,
    resolve_auth,
)
from .auth import AuthMode
from .types import (
    A2ARequest,
    A2AResponse,
    AgentCard,
    DMCACounterNotice,
    DMCACounterNoticeResponse,
    DMCAReport,
    DMCAReportResponse,
    ExtractRequest,
    ExtractResponse,
    FactsBulkRequest,
    FactsBulkResponse,
    FactsRequest,
    FactsResponse,
    MapRequest,
    MapResponse,
    ResearchRequest,
    ResearchResponse,
    ResearchStreamEvent,
    SearchRequest,
    SearchResponse,
)


def _build_httpx_client(
    *,
    base_url: str,
    timeout: float,
    transport: httpx.BaseTransport | None,
    transport_kwargs: Mapping[str, Any],
) -> httpx.Client:
    """Construct httpx.Client with optional cert/verify from auth mode."""
    cert_arg = transport_kwargs.get("cert")
    verify_arg = transport_kwargs.get("verify", True)
    if transport is not None:
        return httpx.Client(base_url=base_url, timeout=timeout, transport=transport)
    if cert_arg is not None:
        return httpx.Client(
            base_url=base_url,
            timeout=timeout,
            cert=cert_arg,
            verify=verify_arg,
        )
    return httpx.Client(base_url=base_url, timeout=timeout, verify=verify_arg)


class Client:
    """Synchronous DeepTap API client.

    Args:
        api_key: Bearer API key (``dt_live_*``). Mutually exclusive with
            ``auth``.
        auth: An explicit :class:`~deeptap.auth.AuthMode` for non-bearer
            paths (DPoP, mTLS).
        base_url: Override the API origin (useful for staging deploys).
        timeout: Per-request timeout in seconds.
        user_agent: Custom UA suffix; the SDK version is always appended.
        transport: Optional pre-built ``httpx.BaseTransport`` (used by
            tests with ``MockTransport``).
    """

    def __init__(
        self,
        *,
        api_key: str | None = None,
        auth: AuthMode | None = None,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        user_agent: str = DEFAULT_USER_AGENT,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._auth = resolve_auth(api_key, auth)
        self._user_agent = user_agent
        self._http = _build_httpx_client(
            base_url=base_url.rstrip("/"),
            timeout=timeout,
            transport=transport,
            transport_kwargs=self._auth.transport_kwargs(),
        )

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> Client:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        _ = (exc_type, exc, tb)
        self.close()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _post_json(
        self,
        path: str,
        body: Mapping[str, Any],
        *,
        idempotency_key: str | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> httpx.Response:
        headers = build_headers(
            user_agent=self._user_agent,
            idempotency_key=idempotency_key,
            extra=extra_headers,
        )
        try:
            req = self._http.build_request("POST", path, json=dict(body), headers=headers)
            self._auth.apply(req)
            resp = self._http.send(req)
        except httpx.HTTPError as exc:
            raise coerce_request_error(exc) from exc
        raise_for_status(resp)
        return resp

    def _get_json(self, path: str) -> httpx.Response:
        headers = build_headers(user_agent=self._user_agent)
        try:
            req = self._http.build_request("GET", path, headers=headers)
            self._auth.apply(req)
            resp = self._http.send(req)
        except httpx.HTTPError as exc:
            raise coerce_request_error(exc) from exc
        raise_for_status(resp)
        return resp

    # ------------------------------------------------------------------
    # Public endpoints
    # ------------------------------------------------------------------

    def search(self, request: SearchRequest) -> SearchResponse:
        """``POST /v1/search`` -- depth 1 / 2 web search."""
        body = request.model_dump(exclude_none=True)
        resp = self._post_json("/v1/search", body)
        return SearchResponse.model_validate(resp.json())

    def search_query(
        self,
        query: str,
        *,
        depth: int = 1,
        provider_class: str | None = None,
        count: int | None = None,
    ) -> SearchResponse:
        """Convenience wrapper: build :class:`SearchRequest` from primitives.

        ``model_validate`` performs runtime validation of the literal
        constraints on ``depth`` / ``provider_class`` so the SDK does not
        rely on a type-checker bypass.
        """
        body: dict[str, Any] = {"query": query, "depth": depth}
        if provider_class is not None:
            body["provider_class"] = provider_class
        if count is not None:
            body["count"] = count
        req = SearchRequest.model_validate(body)
        return self.search(req)

    def research(self, request: ResearchRequest) -> ResearchResponse:
        """``POST /v1/research`` -- depth=3 deep research, returning the
        final envelope after the SSE stream completes.

        For real-time updates use :meth:`stream_research` instead.
        """
        final_event: ResearchStreamEvent | None = None
        for event in self.stream_research(request):
            if event.event == "final":
                final_event = event
            if event.event == "error":
                raise RuntimeError(f"deeptap: research stream error: {event.data}")
        if final_event is None:
            raise RuntimeError("deeptap: research stream ended without a final event")
        return ResearchResponse.model_validate(final_event.data)

    def stream_research(
        self,
        request: ResearchRequest,
        *,
        idempotency_key: str | None = None,
    ) -> Iterator[ResearchStreamEvent]:
        """``POST /v1/research`` -- yield each SSE event as it arrives."""
        body = request.model_dump(exclude_none=True)
        headers = build_headers(
            user_agent=self._user_agent,
            idempotency_key=idempotency_key,
            extra={"Accept": "text/event-stream"},
        )
        # Build the request via the auth-aware path, then stream via
        # the high-level ``stream`` helper which DOES manage the response
        # lifetime as a context manager.
        req = self._http.build_request("POST", "/v1/research", json=body, headers=headers)
        self._auth.apply(req)
        try:
            with self._http.stream(
                req.method, req.url, content=req.content, headers=req.headers
            ) as resp:
                raise_for_status(resp)
                yield from _decode_sse(resp.iter_lines())
        except httpx.HTTPError as exc:
            raise coerce_request_error(exc) from exc

    def extract(self, request: ExtractRequest) -> ExtractResponse:
        """``POST /v1/extract`` -- per-URL content extraction."""
        body = request.model_dump(exclude_none=True)
        resp = self._post_json("/v1/extract", body)
        return ExtractResponse.model_validate(resp.json())

    def map(self, request: MapRequest) -> MapResponse:
        """``POST /v1/map`` -- site link graph."""
        body = request.model_dump(exclude_none=True)
        resp = self._post_json("/v1/map", body)
        return MapResponse.model_validate(resp.json())

    def facts(self, request: FactsRequest) -> FactsResponse:
        """``POST /v1/facts/query`` -- structured fact lookup."""
        if not request.subject and not request.subject_qid:
            raise ValueError("deeptap: facts requires subject or subject_qid")
        body = request.model_dump(exclude_none=True)
        resp = self._post_json("/v1/facts/query", body)
        return FactsResponse.model_validate(resp.json())

    def facts_bulk(self, request: FactsBulkRequest) -> FactsBulkResponse:
        """``POST /v1/facts/bulk-query`` (S25) -- rapid bulk fact lookup.

        Up to 100 (entity_id, predicate) pairs per request. Bills 0.05
        credits per subject regardless of cache hit.
        """
        if not request.subjects:
            raise ValueError("deeptap: facts_bulk requires at least one subject")
        if len(request.subjects) > 100:
            raise ValueError("deeptap: facts_bulk supports at most 100 subjects")
        body = request.model_dump(exclude_none=True)
        resp = self._post_json("/v1/facts/bulk-query", body)
        return FactsBulkResponse.model_validate(resp.json())

    def report_dmca(
        self,
        report: DMCAReport,
        *,
        idempotency_key: str | None = None,
    ) -> DMCAReportResponse:
        """``POST /v1/dmca/report`` -- DMCA takedown intake."""
        body = report.model_dump(exclude_none=True)
        resp = self._post_json("/v1/dmca/report", body, idempotency_key=idempotency_key)
        return DMCAReportResponse.model_validate(resp.json())

    def submit_dmca_counter_notice(
        self,
        notice: DMCACounterNotice,
        *,
        idempotency_key: str | None = None,
    ) -> DMCACounterNoticeResponse:
        """``POST /v1/dmca/counter-notice`` -- counter-notification submission."""
        body = notice.model_dump(exclude_none=True)
        resp = self._post_json("/v1/dmca/counter-notice", body, idempotency_key=idempotency_key)
        return DMCACounterNoticeResponse.model_validate(resp.json())

    # ------------------------------------------------------------------
    # A2A
    # ------------------------------------------------------------------

    def agent_card(self) -> AgentCard:
        """``GET /.well-known/agent-card.json`` -- A2A agent card."""
        resp = self._get_json("/.well-known/agent-card.json")
        return AgentCard.model_validate(resp.json())

    def a2a_jsonrpc(
        self,
        request: A2ARequest,
        *,
        idempotency_key: str | None = None,
    ) -> A2AResponse:
        """``POST /a2a/jsonrpc`` -- A2A JSON-RPC 2.0 transport."""
        body: dict[str, Any] = {
            "jsonrpc": "2.0",
            "method": request.method,
        }
        if request.params is not None:
            body["params"] = request.params
        if request.id is not None:
            body["id"] = request.id
        resp = self._post_json("/a2a/jsonrpc", body, idempotency_key=idempotency_key)
        return A2AResponse.model_validate(resp.json())


# ---------------------------------------------------------------------------
# SSE decoding
# ---------------------------------------------------------------------------


def _decode_sse(lines: Iterator[str]) -> Iterator[ResearchStreamEvent]:
    """Decode an SSE stream into :class:`ResearchStreamEvent` instances.

    The DeepTap research endpoint always JSON-encodes its event payloads,
    so this decoder only handles the JSON case -- a non-JSON ``data:``
    line is wrapped into ``{"raw": <text>}`` for caller diagnostics.
    """
    event_name = "message"
    data_buf: list[str] = []

    def flush() -> Iterator[ResearchStreamEvent]:
        nonlocal event_name, data_buf
        if not data_buf:
            return
        raw = "\n".join(data_buf)
        try:
            parsed: Any = json.loads(raw)
            payload: dict[str, Any] = parsed if isinstance(parsed, dict) else {"raw": parsed}
        except json.JSONDecodeError:
            payload = {"raw": raw}
        yield ResearchStreamEvent(event=event_name, data=payload)
        event_name = "message"
        data_buf = []

    for raw_line in lines:
        line = raw_line.rstrip("\r")
        if line == "":
            yield from flush()
            continue
        if line.startswith(":"):
            # SSE comment / keep-alive
            continue
        if line.startswith("event:"):
            event_name = line[6:].strip() or "message"
            continue
        if line.startswith("data:"):
            data_buf.append(line[5:].lstrip(" "))
            continue
        # Unknown SSE field (id:, retry:, etc.) -- ignore.
    yield from flush()


__all__ = ["Client"]
