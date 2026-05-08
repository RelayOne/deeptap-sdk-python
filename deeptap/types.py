"""Pydantic models mirroring the DeepTap v1 wire DTOs.

These types are kept deliberately permissive on optional fields (most
envelope fields are stamped server-side) so that minor server-side
additions do not break a pinned SDK version. Strict validation runs
against required fields only; unknown fields are tolerated by default.
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# ---------------------------------------------------------------------------
# Common envelope blocks
# ---------------------------------------------------------------------------


class _Base(BaseModel):
    """Project-wide config for SDK models.

    ``populate_by_name`` lets callers construct request models using the
    snake_case wire keys (matching the Go server) directly.
    ``extra='allow'`` keeps the SDK forward-compatible against
    server-side envelope additions.
    """

    model_config = ConfigDict(populate_by_name=True, extra="allow")


class RateLimitView(_Base):
    limit: int
    remaining: int
    reset_ms: int


# ---------------------------------------------------------------------------
# /v1/search
# ---------------------------------------------------------------------------

ProviderClass = Literal["safe", "fast"]
SafeMode = Literal["off", "moderate", "strict", "agent"]
Depth = Literal[1, 2]


class SearchRequest(_Base):
    query: str
    depth: Depth = 1
    provider_class: ProviderClass | None = None
    count: int | None = None
    country: str | None = None
    language: str | None = None
    safe_mode: SafeMode | None = None
    sub_queries: list[str] | None = None
    include_ledger: bool | None = None
    source_suggest: bool | None = None


class SearchResult(_Base):
    url: str
    normalized_url: str | None = None
    title: str | None = None
    snippet: str | None = None
    domain: str | None = None
    score: float | None = None
    published_at: datetime | None = None
    rerank_score: float | None = None


class DecompositionView(_Base):
    model: str | None = None
    provider: str | None = None
    generation_id: str | None = None
    sub_queries: list[str] | None = None
    tokens_prompt: int | None = None
    tokens_completion: int | None = None
    cost_usd: float | None = None
    latency_ms: int | None = None


class RerankerView(_Base):
    model: str | None = None
    implementation: str | None = None
    latency_ms: int | None = None
    docs_scored: int | None = None
    error: str | None = None


class SearchResponse(_Base):
    request_id: str
    as_of: datetime
    response_time_ms: int
    credits_used: float
    cache_hit: bool
    cache_hit_type: str | None = None
    cache_keys_hit: list[str] | None = None
    prompt_injection_score: float
    provider: str
    depth: int
    rounds_executed: int | None = None
    stop_reason: str | None = None
    results: list[SearchResult] = Field(default_factory=list)
    warnings: list[str] | None = None
    unsafe_reasons: list[str] | None = None
    freshness_class: str | None = None
    freshness_reason: str | None = None
    decomposition: DecompositionView | None = None
    reranker: RerankerView | None = None
    rate_limit: RateLimitView | None = None


# ---------------------------------------------------------------------------
# /v1/research  (depth-3 SSE)
# ---------------------------------------------------------------------------


class ResearchRequest(_Base):
    query: str
    provider_class: ProviderClass | None = None
    safe_mode: SafeMode | None = None
    include_ledger: bool | None = None
    max_rounds: int | None = None
    timeout_ms: int | None = None


class ResearchStreamEvent(_Base):
    """One Server-Sent Event from /v1/research.

    The ``event`` field is the SSE event name (e.g. ``"round"``,
    ``"final"``, ``"error"``). ``data`` is the decoded JSON payload.
    """

    event: str
    data: dict[str, object] = Field(default_factory=dict)


class ResearchResponse(_Base):
    """Final ``event: final`` envelope from /v1/research."""

    request_id: str
    as_of: datetime
    response_time_ms: int
    credits_used: float
    cache_hit: bool
    cache_hit_type: str | None = None
    cache_keys_hit: list[str] | None = None
    depth: int
    rounds_executed: int
    stop_reason: str | None = None
    provider: str | None = None
    results: list[SearchResult] = Field(default_factory=list)
    warnings: list[str] | None = None
    unsafe_reasons: list[str] | None = None
    decomposition: DecompositionView | None = None
    rate_limit: RateLimitView | None = None


# ---------------------------------------------------------------------------
# /v1/extract
# ---------------------------------------------------------------------------


class ExtractRequest(_Base):
    urls: list[str]
    query: str | None = None
    mode: Literal["excerpt", "full"] | None = None
    safe_mode: Literal["off", "agent"] | None = None
    timeout_ms: int | None = None


class ExtractResult(_Base):
    url: str
    normalized_url: str | None = None
    title: str | None = None
    domain: str | None = None
    excerpt: str | None = None
    text: str | None = None
    content_length: int | None = None
    extracted_at: datetime | None = None
    warnings: list[str] | None = None
    sanitized_content: str | None = None
    untrusted_content: str | None = None
    trusted_snippet: str | None = None
    prompt_injection_score: float | None = None
    unsafe_reasons: list[str] | None = None


class FirewallView(_Base):
    layer1_stripped_bytes: int
    layer1_patterns_matched: list[str] | None = None
    layer2_model: str | None = None
    layer2_implementation: str
    layer2_latency_ms: int | None = None
    layer2_docs_scored: int | None = None


class ExtractResponse(_Base):
    request_id: str
    as_of: datetime
    response_time_ms: int
    credits_used: float
    cache_hit: bool
    cache_hit_type: str | None = None
    cache_keys_hit: list[str] | None = None
    prompt_injection_score: float
    unsafe_reasons: list[str] | None = None
    sanitized_content_bytes: int | None = None
    untrusted_content_bytes: int | None = None
    firewall: FirewallView | None = None
    safe_mode_applied: str | None = None
    results: list[ExtractResult] = Field(default_factory=list)
    rate_limit: RateLimitView | None = None


# ---------------------------------------------------------------------------
# /v1/map
# ---------------------------------------------------------------------------


class MapRequest(_Base):
    url: str
    max_depth: int | None = None
    max_breadth: int | None = None
    limit: int | None = None
    allow_external: bool | None = None
    include_subdomains: bool | None = None
    exclude: list[str] | None = None
    provider_class: ProviderClass | None = None


class MapSources(_Base):
    robots_sitemap_urls: int = 0
    sitemap_urls: int = 0
    html_crawl_urls: int = 0
    pages_fetched: int = 0


class MapResponse(_Base):
    request_id: str
    as_of: datetime
    response_time_ms: int
    url: str
    credits_used: float
    results: list[str] = Field(default_factory=list)
    sources: MapSources = Field(default_factory=MapSources)
    dropped: int = 0
    truncated: bool = False
    prompt_injection_score: float = 0.0


# ---------------------------------------------------------------------------
# /v1/facts/query
# ---------------------------------------------------------------------------

FactType = Literal["permanent", "slow_decay", "moderate_decay", "fast_decay", "volatile"]
Stance = Literal["supports", "contradicts", "neutral"]


class Evidence(_Base):
    source_url: str | None = None
    domain: str | None = None
    stance: Stance | None = None
    nli_score: float | None = None
    discovered_at: datetime | None = None


class Fact(_Base):
    id: str
    subject_qid: str | None = None
    subject_text: str
    predicate: str
    object_text: str
    object_type: str | None = None
    fact_type: FactType | None = None
    confidence_base: float
    effective_confidence: float
    last_confirmed_at: datetime
    evidence_count: int
    conflict_flag: bool
    evidence: list[Evidence] | None = None


class FactsRequest(_Base):
    subject: str | None = None
    subject_qid: str | None = None
    predicate: str | None = None
    min_confidence: float | None = None
    include_evidence: bool | None = None
    max_results: int | None = None


class FactsResponse(_Base):
    request_id: str
    as_of: datetime
    response_time_ms: int
    credits_used: float
    cache_hit: bool
    prompt_injection_score: float | None = None
    facts: list[Fact] = Field(default_factory=list)
    rate_limit: RateLimitView | None = None


# ---------------------------------------------------------------------------
# /v1/facts/bulk-query (S25)
# ---------------------------------------------------------------------------


class FactsBulkSubject(_Base):
    entity_id: str
    predicate: str


class FactsBulkRequest(_Base):
    subjects: list[FactsBulkSubject]
    min_confidence: float | None = None
    include_provenance: bool | None = None
    include_explanation: bool | None = None
    max_evidence: int | None = None


class FactsBulkProvenance(_Base):
    source_url: str | None = None
    domain: str | None = None
    domain_trust_tier: str | None = None
    stance: str | None = None
    nli_score: float | None = None
    discovered_at: datetime | None = None


class FactsBulkExplanation(_Base):
    base_confidence: float
    decay_factor: float
    evidence_count: int
    evidence_count_factor: float
    evidence_diversity: float
    evidence_diversity_factor: float
    effective_confidence: float
    effective_confidence_formula: str


class FactsBulkResult(_Base):
    subject_entity_id: str
    predicate: str
    object_text: str | None = None
    effective_confidence: float | None = None
    fact_type: str | None = None
    last_confirmed_at: datetime | None = None
    provenance: list[FactsBulkProvenance] | None = None
    explanation: FactsBulkExplanation | None = None
    cache_hit: bool = False


class FactsBulkStats(_Base):
    cache_lookup_ms: int = 0
    db_lookup_ms: int = 0
    provenance_ms: int = 0
    total_ms: int = 0


class FactsBulkResponse(_Base):
    request_id: str
    as_of: datetime
    response_time_ms: int
    credits_used: float
    # Server emits the cache status under the legacy "cache_hit" JSON
    # field for shape symmetry with /v1/facts/query.
    cache_hit: str = ""
    prompt_injection_score: float | None = None
    results: list[FactsBulkResult] = Field(default_factory=list)
    stats: FactsBulkStats | None = None
    rate_limit: RateLimitView | None = None


# ---------------------------------------------------------------------------
# /v1/dmca/report (and counter-notice)
# ---------------------------------------------------------------------------


class DMCAReport(_Base):
    requester_name: str
    requester_email: str
    requester_address: str
    requester_phone: str
    sworn_statement: bool
    good_faith_statement: bool
    original_work: str
    urls: list[str]
    agent_of: str | None = None
    evidence_url: str | None = None


class DMCAReportResponse(_Base):
    dmca_request_id: str
    status: str
    expected_action_within: str


class DMCACounterNotice(_Base):
    dmca_request_id: str
    token: str
    submitter_name: str
    submitter_email: str
    submitter_address: str
    consent_to_jurisdiction: bool
    sworn_statement: bool
    original_url_set: list[str]


class DMCACounterNoticeResponse(_Base):
    counter_notice_id: str
    reinstate_at: datetime


# ---------------------------------------------------------------------------
# A2A (.well-known/agent-card.json + JSON-RPC)
# ---------------------------------------------------------------------------


class AgentCard(_Base):
    """Subset of the A2A AgentCard schema published by DeepTap.

    The wire shape is governed by the upstream a2a-go module; the SDK
    exposes the canonical headline fields and tolerates the rest via
    ``model_config.extra='allow'``.
    """

    name: str | None = None
    description: str | None = None
    version: str | None = None
    url: str | None = None
    skills: list[dict[str, object]] | None = None


JSONRPCParams = dict[str, object] | list[object] | None


class A2ARequest(_Base):
    method: str
    params: JSONRPCParams = None
    id: str | int | None = None


class A2AResponse(_Base):
    jsonrpc: str = "2.0"
    id: str | int | None = None
    result: dict[str, object] | None = None
    error: dict[str, object] | None = None
