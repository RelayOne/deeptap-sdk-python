"""Typed exception hierarchy for the DeepTap SDK.

Every HTTP failure surface raised by :class:`deeptap.Client` /
:class:`deeptap.AsyncClient` is a subclass of :class:`DeepTapError`, so a
caller that does not care about granularity can ``except DeepTapError``
once and call it done.
"""
from __future__ import annotations


class DeepTapError(Exception):
    """Base class for every error raised by the SDK."""


class APIError(DeepTapError):
    """Server returned a non-2xx response.

    Attributes:
        status_code: HTTP status code (e.g. 502).
        problem_type: ``type`` field from the RFC 7807 problem document.
        request_id: Server-assigned request id, when present.
        body: Raw response body (truncated to ~4 KiB).
    """

    status_code: int
    problem_type: str
    request_id: str | None
    body: str

    def __init__(
        self,
        status_code: int,
        problem_type: str,
        detail: str,
        request_id: str | None = None,
        body: str = "",
    ) -> None:
        super().__init__(f"deeptap api {status_code} {problem_type}: {detail}")
        self.status_code = status_code
        self.problem_type = problem_type
        self.request_id = request_id
        self.body = body


class BadRequestError(APIError):
    """4xx with status 400 -- caller-supplied input is invalid."""


class AuthenticationError(APIError):
    """401 -- the API key / DPoP token / mTLS cert was rejected."""


class PaymentRequiredError(APIError):
    """402 -- payment required (x402 / MPP / out-of-credit)."""


class NotFoundError(APIError):
    """404 -- resource not found."""


class RateLimitedError(APIError):
    """429 -- the rate-limit middleware capped the caller.

    The ``retry_after`` attribute mirrors the ``Retry-After`` header in
    seconds, when supplied by the server.
    """

    retry_after: float | None

    def __init__(
        self,
        status_code: int,
        problem_type: str,
        detail: str,
        request_id: str | None = None,
        body: str = "",
        retry_after: float | None = None,
    ) -> None:
        super().__init__(status_code, problem_type, detail, request_id, body)
        self.retry_after = retry_after


class ServerError(APIError):
    """5xx other than upstream-specific codes."""


class UpstreamError(APIError):
    """502 / 503 / 504 -- upstream provider failure or timeout."""
