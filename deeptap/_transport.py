"""Internal helpers shared by the sync + async clients.

Centralises:

  * Header / auth application
  * Problem-document parsing -> typed exception mapping
  * Default base URL handling

Keeping these out of ``client.py`` / ``async_client.py`` avoids the kind
of "two slightly different copies of the same logic" drift that bites
SDKs as endpoints grow.
"""
from __future__ import annotations

import json

import httpx

from .auth import AuthMode, BearerAuth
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

DEFAULT_BASE_URL = "https://api.deeptap.ai"
DEFAULT_TIMEOUT_SECONDS = 30.0
DEFAULT_USER_AGENT = "deeptap-python/0.1.0"


def resolve_auth(api_key: str | None, auth: AuthMode | None) -> AuthMode:
    """Pick an auth mode from the constructor's two ergonomic options.

    Callers may pass either ``api_key=`` (most common) OR an explicit
    ``auth=`` instance for DPoP / mTLS. Supplying both is a programming
    error -- the SDK would silently ignore one of them otherwise.
    """
    if auth is not None and api_key is not None:
        raise ValueError("deeptap: pass either api_key or auth, not both")
    if auth is not None:
        return auth
    if api_key is not None:
        return BearerAuth(api_key=api_key)
    raise ValueError("deeptap: api_key or auth required")


def build_headers(
    *,
    user_agent: str,
    idempotency_key: str | None = None,
    extra: dict[str, str] | None = None,
) -> dict[str, str]:
    """Compose the headers shared across every endpoint.

    ``Authorization`` is intentionally NOT set here -- it is applied by
    :class:`~deeptap.auth.AuthMode` at request-send time so DPoP / mTLS
    can override the bearer default.
    """
    h = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": user_agent,
    }
    if idempotency_key:
        h["Idempotency-Key"] = idempotency_key
    if extra:
        h.update(extra)
    return h


def raise_for_status(resp: httpx.Response) -> None:
    """Translate an httpx response into a typed :class:`DeepTapError`.

    The DeepTap API returns RFC 7807 ``application/problem+json`` for
    every non-2xx, but defensive callers should not assume that -- a
    misbehaving proxy can return text/html. This helper handles both.
    """
    if 200 <= resp.status_code < 300:
        return

    body_text = ""
    problem_type = "unknown"
    detail = ""
    request_id: str | None = None

    try:
        body_text = resp.text
    except (httpx.DecodingError, UnicodeDecodeError):
        body_text = "<binary>"
    body_text = body_text[:4096]

    try:
        parsed = resp.json()
        if isinstance(parsed, dict):
            problem_type = str(parsed.get("type") or parsed.get("error") or "unknown")
            detail = str(parsed.get("detail") or parsed.get("message") or body_text[:200])
            req_id = parsed.get("request_id")
            if isinstance(req_id, str):
                request_id = req_id
    except (json.JSONDecodeError, ValueError):
        detail = body_text[:200]

    if request_id is None:
        # Common header alternative when the body isn't JSON.
        header_id = resp.headers.get("x-request-id") or resp.headers.get("X-Request-ID")
        if header_id:
            request_id = header_id

    status = resp.status_code
    cls: type[APIError]
    if status == 400:
        cls = BadRequestError
    elif status == 401:
        cls = AuthenticationError
    elif status == 402:
        cls = PaymentRequiredError
    elif status == 404:
        cls = NotFoundError
    elif status == 429:
        retry_after_raw = resp.headers.get("retry-after") or resp.headers.get("Retry-After")
        retry_after: float | None = None
        if retry_after_raw:
            try:
                retry_after = float(retry_after_raw)
            except ValueError as parse_err:
                # Server sent an HTTP-date or non-numeric Retry-After.
                # The caller still needs the typed exception, so fall
                # back to None and continue rather than re-raise.
                retry_after = None
                _ = parse_err
        raise RateLimitedError(
            status_code=status,
            problem_type=problem_type,
            detail=detail,
            request_id=request_id,
            body=body_text,
            retry_after=retry_after,
        )
    elif status in (502, 503, 504):
        cls = UpstreamError
    elif 500 <= status < 600:
        cls = ServerError
    else:
        cls = APIError

    raise cls(
        status_code=status,
        problem_type=problem_type,
        detail=detail,
        request_id=request_id,
        body=body_text,
    )


def coerce_request_error(exc: Exception) -> DeepTapError:
    """Wrap a transport-level exception into the SDK's hierarchy."""
    return DeepTapError(f"deeptap: transport error: {exc}")
