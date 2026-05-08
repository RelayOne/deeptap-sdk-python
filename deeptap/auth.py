"""Auth modes accepted by the DeepTap API.

The server's middleware (see ``internal/middleware/payment_dispatch.go``)
inspects the ``Authorization`` header scheme to route requests:

  * ``Bearer <api-key>``  -- API-key path (``dt_live_*``)
  * ``DPoP <token>``      -- session-token path
  * mTLS                  -- client certificate (handled by the underlying
                             httpx transport, not a header)

The :class:`AuthMode` protocol is the single integration point. Each
implementation knows how to mutate the outgoing request -- header for
Bearer/DPoP, or transport-level config for mTLS.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

import httpx


@runtime_checkable
class AuthMode(Protocol):
    """Pluggable auth strategy.

    Implementations apply themselves to a :class:`httpx.Request` (for
    header-based schemes) and / or supply httpx transport options via
    :meth:`transport_kwargs` (for mTLS). Returning an empty dict from
    :meth:`transport_kwargs` is the no-op for header-only modes.
    """

    def apply(self, request: httpx.Request) -> None:
        ...

    def transport_kwargs(self) -> dict[str, object]:
        ...


@dataclass(frozen=True)
class BearerAuth:
    """API-key bearer token (``Authorization: Bearer dt_live_*``)."""

    api_key: str

    def __post_init__(self) -> None:
        if not self.api_key:
            raise ValueError("deeptap: api_key required")

    def apply(self, request: httpx.Request) -> None:
        request.headers["Authorization"] = f"Bearer {self.api_key}"

    def transport_kwargs(self) -> dict[str, object]:
        return {}


@dataclass(frozen=True)
class DPoPAuth:
    """DPoP-bound session token (``Authorization: DPoP <token>``).

    The SDK does NOT mint the DPoP proof JWT itself -- callers compute it
    out-of-band (typically using a key-bound JWS library) and supply the
    resulting opaque token via this auth mode.
    """

    token: str
    proof_header: str | None = None  # value for the ``DPoP`` header, if present

    def __post_init__(self) -> None:
        if not self.token:
            raise ValueError("deeptap: DPoP token required")

    def apply(self, request: httpx.Request) -> None:
        request.headers["Authorization"] = f"DPoP {self.token}"
        if self.proof_header:
            request.headers["DPoP"] = self.proof_header

    def transport_kwargs(self) -> dict[str, object]:
        return {}


@dataclass(frozen=True)
class MTLSAuth:
    """Mutual-TLS client authentication.

    ``cert`` is either a path to a combined PEM (cert + key) or a
    ``(cert_path, key_path)`` tuple. ``verify`` accepts the same range of
    values as httpx's ``verify`` argument: a CA bundle path, ``True``,
    or ``False`` (the latter only for local development).
    """

    cert: str | tuple[str, str]
    verify: str | bool = True

    def apply(self, request: httpx.Request) -> None:
        # mTLS is configured at the transport layer; no header to set.
        # The request reference is intentionally unused for this auth mode.
        _ = request
        return None

    def transport_kwargs(self) -> dict[str, object]:
        return {"cert": self.cert, "verify": self.verify}
