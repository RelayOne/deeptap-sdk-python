"""Asynchronous DeepTap client backed by httpx.AsyncClient.

Mirrors :class:`deeptap.Client` method-for-method. The only behavioural
difference is :meth:`stream_research`, which yields via ``async for``.
"""
from __future__ import annotations

import json
from collections.abc import AsyncIterator, Mapping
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


def _build_async_client(
    *,
    base_url: str,
    timeout: float,
    transport: httpx.AsyncBaseTransport | None,
    transport_kwargs: Mapping[str, Any],
) -> httpx.AsyncClient:
    cert_arg = transport_kwargs.get("cert")
    verify_arg = transport_kwargs.get("verify", True)
    if transport is not None:
        return httpx.AsyncClient(base_url=base_url, timeout=timeout, transport=transport)
    if cert_arg is not None:
        return httpx.AsyncClient(
            base_url=base_url,
            timeout=timeout,
            cert=cert_arg,
            verify=verify_arg,
        )
    return httpx.AsyncClient(base_url=base_url, timeout=timeout, verify=verify_arg)


class AsyncClient:
    """Async DeepTap API client. See :class:`deeptap.Client` for arg docs."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        auth: AuthMode | None = None,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        user_agent: str = DEFAULT_USER_AGENT,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._auth = resolve_auth(api_key, auth)
        self._user_agent = user_agent
        self._http = _build_async_client(
            base_url=base_url.rstrip("/"),
            timeout=timeout,
            transport=transport,
            transport_kwargs=self._auth.transport_kwargs(),
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def __aenter__(self) -> AsyncClient:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        _ = (exc_type, exc, tb)
        await self.aclose()

    async def _post_json(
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
            resp = await self._http.send(req)
        except httpx.HTTPError as exc:
            raise coerce_request_error(exc) from exc
        raise_for_status(resp)
        return resp

    async def _get_json(self, path: str) -> httpx.Response:
        headers = build_headers(user_agent=self._user_agent)
        try:
            req = self._http.build_request("GET", path, headers=headers)
            self._auth.apply(req)
            resp = await self._http.send(req)
        except httpx.HTTPError as exc:
            raise coerce_request_error(exc) from exc
        raise_for_status(resp)
        return resp

    async def search(self, request: SearchRequest) -> SearchResponse:
        body = request.model_dump(exclude_none=True)
        resp = await self._post_json("/v1/search", body)
        return SearchResponse.model_validate(resp.json())

    async def research(self, request: ResearchRequest) -> ResearchResponse:
        final_event: ResearchStreamEvent | None = None
        async for event in self.stream_research(request):
            if event.event == "final":
                final_event = event
            if event.event == "error":
                raise RuntimeError(f"deeptap: research stream error: {event.data}")
        if final_event is None:
            raise RuntimeError("deeptap: research stream ended without a final event")
        return ResearchResponse.model_validate(final_event.data)

    async def stream_research(
        self,
        request: ResearchRequest,
        *,
        idempotency_key: str | None = None,
    ) -> AsyncIterator[ResearchStreamEvent]:
        body = request.model_dump(exclude_none=True)
        headers = build_headers(
            user_agent=self._user_agent,
            idempotency_key=idempotency_key,
            extra={"Accept": "text/event-stream"},
        )
        try:
            req = self._http.build_request("POST", "/v1/research", json=body, headers=headers)
            self._auth.apply(req)
            async with self._http.stream(
                req.method, req.url, content=req.content, headers=req.headers
            ) as resp:
                raise_for_status(resp)
                async for event in _decode_sse_async(resp.aiter_lines()):
                    yield event
        except httpx.HTTPError as exc:
            raise coerce_request_error(exc) from exc

    async def extract(self, request: ExtractRequest) -> ExtractResponse:
        body = request.model_dump(exclude_none=True)
        resp = await self._post_json("/v1/extract", body)
        return ExtractResponse.model_validate(resp.json())

    async def map(self, request: MapRequest) -> MapResponse:
        body = request.model_dump(exclude_none=True)
        resp = await self._post_json("/v1/map", body)
        return MapResponse.model_validate(resp.json())

    async def facts(self, request: FactsRequest) -> FactsResponse:
        if not request.subject and not request.subject_qid:
            raise ValueError("deeptap: facts requires subject or subject_qid")
        body = request.model_dump(exclude_none=True)
        resp = await self._post_json("/v1/facts/query", body)
        return FactsResponse.model_validate(resp.json())

    async def facts_bulk(self, request: FactsBulkRequest) -> FactsBulkResponse:
        """``POST /v1/facts/bulk-query`` (S25) -- async bulk fact lookup.

        Up to 100 (entity_id, predicate) pairs per request. Bills 0.05
        credits per subject regardless of cache hit.
        """
        if not request.subjects:
            raise ValueError("deeptap: facts_bulk requires at least one subject")
        if len(request.subjects) > 100:
            raise ValueError("deeptap: facts_bulk supports at most 100 subjects")
        body = request.model_dump(exclude_none=True)
        resp = await self._post_json("/v1/facts/bulk-query", body)
        return FactsBulkResponse.model_validate(resp.json())

    async def report_dmca(
        self,
        report: DMCAReport,
        *,
        idempotency_key: str | None = None,
    ) -> DMCAReportResponse:
        body = report.model_dump(exclude_none=True)
        resp = await self._post_json("/v1/dmca/report", body, idempotency_key=idempotency_key)
        return DMCAReportResponse.model_validate(resp.json())

    async def submit_dmca_counter_notice(
        self,
        notice: DMCACounterNotice,
        *,
        idempotency_key: str | None = None,
    ) -> DMCACounterNoticeResponse:
        body = notice.model_dump(exclude_none=True)
        resp = await self._post_json(
            "/v1/dmca/counter-notice", body, idempotency_key=idempotency_key
        )
        return DMCACounterNoticeResponse.model_validate(resp.json())

    async def agent_card(self) -> AgentCard:
        resp = await self._get_json("/.well-known/agent-card.json")
        return AgentCard.model_validate(resp.json())

    async def a2a_jsonrpc(
        self,
        request: A2ARequest,
        *,
        idempotency_key: str | None = None,
    ) -> A2AResponse:
        body: dict[str, Any] = {"jsonrpc": "2.0", "method": request.method}
        if request.params is not None:
            body["params"] = request.params
        if request.id is not None:
            body["id"] = request.id
        resp = await self._post_json("/a2a/jsonrpc", body, idempotency_key=idempotency_key)
        return A2AResponse.model_validate(resp.json())


async def _decode_sse_async(
    lines: AsyncIterator[str],
) -> AsyncIterator[ResearchStreamEvent]:
    """Async-iterator twin of the sync SSE decoder."""
    event_name = "message"
    data_buf: list[str] = []

    def consume() -> ResearchStreamEvent | None:
        nonlocal event_name, data_buf
        if not data_buf:
            return None
        raw = "\n".join(data_buf)
        try:
            parsed: Any = json.loads(raw)
            payload: dict[str, Any] = parsed if isinstance(parsed, dict) else {"raw": parsed}
        except json.JSONDecodeError:
            payload = {"raw": raw}
        ev = ResearchStreamEvent(event=event_name, data=payload)
        event_name = "message"
        data_buf = []
        return ev

    async for raw_line in lines:
        line = raw_line.rstrip("\r")
        if line == "":
            ev = consume()
            if ev is not None:
                yield ev
            continue
        if line.startswith(":"):
            continue
        if line.startswith("event:"):
            event_name = line[6:].strip() or "message"
            continue
        if line.startswith("data:"):
            data_buf.append(line[5:].lstrip(" "))
            continue
    ev = consume()
    if ev is not None:
        yield ev
