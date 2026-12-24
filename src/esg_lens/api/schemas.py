"""Public response contracts. Nullable evidence stays nullable on the wire."""
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class Response(BaseModel):
    model_config = ConfigDict(extra='allow')


class Problem(Response):
    type: str
    title: str
    status: int
    instance: str
    detail: str | None = None


class Health(Response):
    status: str
    db: str
    models_loaded: bool
    version: str


class Queued(Response):
    job_id: str
    status: str
    tickers: list[str]
    n_total: int
    created_at: str
    estimated_seconds: int
    links: dict[str, str]


class Progress(Response):
    completed: int
    failed: int
    total: int
    percent: float
    current_ticker: str | None
    current_stage: str | None


class JobItem(Response):
    ticker: str
    status: str
    n_documents: int
    score: float | None
    error: str | None


class Summary(Response):
    portfolio_score: float | None
    weighting: str
    scored: int
    unscored: int


class Job(Response):
    job_id: str
    status: Literal['queued', 'running', 'done', 'partial', 'failed', 'cancelled']
    items: list[JobItem]
    error: str | None
    created_at: str
    started_at: str | None
    finished_at: str | None
    progress: Progress
    summary: Summary | None = None
    links: dict[str, list[str]] | None = None


class Pillar(Response):
    score: float | None
    penalty: float
    n_signals: int | None
    status: str


class Score(Response):
    composite: float | None
    status: str
    confidence: float
    sector_percentile: float | None
    pillars: dict[str, Pillar]
    pillar_weights: dict[str, float] | None
    pillar_weights_note: str


class Company(Response):
    name: str
    sector: str | None
    industry: str | None
    country: str | None
    market_cap: int | None


class Contributor(Response):
    signal_id: int
    pillar: str
    category: str
    title: str | None
    url: str | None
    domain: str | None
    source: str
    publisher: str | None
    url_is_wrapper: bool
    source_tier: int | None
    published_at: str
    sentiment: float
    controversy_severity: int
    controversy_terms: list[str]
    polarity: float
    weight_evidence: float
    weight_source: float
    weight_recency: float
    weight_category: float
    relevance: float
    weight: float
    contribution: float | None


class Evidence(Response):
    n_documents_collected: int
    n_documents_esg_relevant: int
    window: dict[str, str | None]
    sources: dict[str, int]
    source_coverage: dict[str, dict[str, str | None]]
    top_contributors: list[Contributor] | None = None


class Benchmark(Response):
    external_esg_score: float | None
    external_esg_provider: str | None
    note: str


class Methodology(Response):
    version: str
    config_hash: str
    docs_url: str


class CompanyScore(Response):
    ticker: str
    company: Company
    score: Score
    evidence: Evidence
    benchmark: Benchmark
    methodology: Methodology
    computed_at: str
    is_stale: bool


class HistoryItem(Response):
    computed_at: str
    composite_score: float | None
    e_score: float | None
    s_score: float | None
    g_score: float | None
    confidence: float
    status: str
    methodology_version: str
    config_hash: str


class History(Response):
    ticker: str
    items: list[HistoryItem]


class Document(Response):
    id: int
    title: str | None
    url: str | None
    source: str
    domain: str | None
    published_at: str | None
    signal_id: int | None
    pillar: str | None
    category: str | None
    included: int | None
    exclusion_reason: str | None


class Documents(Response):
    ticker: str
    limit: int
    offset: int
    items: list[Document]


class SourceAttempt(Response):
    source: str
    ticker: str
    status: str
    n_fetched: int
    error: str | None
    ran_at: str


class Sources(Response):
    scope: str
    items: list[SourceAttempt]


class MethodologyConfig(Methodology):
    weights: dict[str, Any]
