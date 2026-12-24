"""Collector ABC, RawDocument dataclass, content_hash helper, collection_runs writer."""

from __future__ import annotations

import abc
import asyncio
import hashlib
import sqlite3
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime

import structlog

from esg_lens.collectors.http import get_http_client
from esg_lens.config import settings

log = structlog.get_logger(__name__)


def content_hash(title: str | None, external_id: str | None, url: str | None = None) -> str:
    """Compute content_hash per data_model.md: sha256(lower(stripped title) | coalesce(external_id, url, ''))"""
    t = (title or "").strip().lower()
    key = external_id or url or ""
    return hashlib.sha256(f"{t}|{key}".encode()).hexdigest()


@dataclass
class RawDocument:
    ticker: str
    source: str  # CHECK gdelt|edgar|yfinance|newsapi
    doc_type: str  # CHECK news|filing_section|press_release
    content_hash: str
    title: str | None = None
    body: str | None = None
    url: str | None = None
    domain: str | None = None
    external_id: str | None = None
    published_at: str | None = None  # ISO-8601 UTC TEXT
    filing_type: str | None = None  # 10-K 8-K DEF 14A
    filing_section: str | None = None  # Item 1 Item 1A
    raw_json: str | None = None
    collected_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    def __post_init__(self) -> None:
        # Validate CHECK constraints
        if self.source not in ("gdelt", "edgar", "yfinance", "newsapi", "google_rss", "sec_litigation", "gdelt_bulk"):
            raise ValueError(f"Unknown document source {self.source!r}")
        if self.doc_type not in ("news", "filing_section", "press_release"):
            raise ValueError(f"doc_type must be news|filing_section|press_release, got {self.doc_type!r}")
        if self.filing_type is not None and self.filing_type not in ("10-K", "8-K", "DEF 14A"):
            raise ValueError(f"filing_type must be 10-K|8-K|DEF 14A, got {self.filing_type!r}")
        if self.filing_section is not None and self.filing_section not in ("Item 1", "Item 1A"):
            raise ValueError(f"filing_section must be Item 1|Item 1A, got {self.filing_section!r}")
        # Auto-compute content_hash if empty or placeholder
        if not self.content_hash:
            self.content_hash = content_hash(self.title, self.external_id, self.url)


class Collector(abc.ABC):
    """Abstract collector — never raises, writes collection_runs via safe_fetch."""

    source: str

    @abc.abstractmethod
    async def fetch(
        self,
        ticker: str,
        since: str | None = None,
        *,
        job_id: str | None = None,
        force_refresh: bool = False,
    ) -> list[RawDocument]:
        ...

    # Set by safe_fetch for the duration of a fetch, so a collector can persist metadata it
    # resolves along the way (e.g. EDGAR writing back companies.cik). fetch() deliberately does
    # not take a connection — collectors return documents, they do not own persistence — but a
    # resolved identifier is worth keeping rather than rediscovering every run.
    conn: sqlite3.Connection | None = None

    async def safe_fetch(
        self,
        conn: sqlite3.Connection,
        ticker: str,
        since: str | None = None,
        *,
        job_id: str | None = None,
        force_refresh: bool = False,
    ) -> list[RawDocument]:
        t0 = time.monotonic()
        self.partial_reason = None
        self.conn = conn
        self.last_run_id: int | None = None
        try:
            # G-3: bound the fetch. Retries against a throttled host otherwise run unbounded.
            docs = await asyncio.wait_for(
                self.fetch(ticker, since, job_id=job_id, force_refresh=force_refresh),
                timeout=settings.COLLECTOR_TIMEOUT_SECONDS,
            )
            if self.partial_reason and not docs:
                raise RuntimeError(self.partial_reason)
            duration_ms = int((time.monotonic() - t0) * 1000)
            # N1: n_new is NOT len(docs) — that is n_fetched again, and it made collection_runs
            # read "12 new" on a re-run that inserted zero rows. The caller owns insertion, so it
            # reports the real count via update_run_new_count(). Left NULL until it does.
            self.last_run_id = self._write_run(
                conn, ticker, job_id, "partial" if self.partial_reason else "ok",
                len(docs), None, self.partial_reason, duration_ms, since, None
            )
            return docs
        except TimeoutError:
            duration_ms = int((time.monotonic() - t0) * 1000)
            err = f"collector exceeded {settings.COLLECTOR_TIMEOUT_SECONDS}s budget"
            log.error("collector_timeout", ticker=ticker, source=self.source, timeout_s=settings.COLLECTOR_TIMEOUT_SECONDS)
            self.last_run_id = self._write_run(
                conn, ticker, job_id, "failed", 0, 0, err, duration_ms, since, None
            )
            return []
        except Exception as e:  # noqa: BLE001 - provider boundary must record failures and continue
            duration_ms = int((time.monotonic() - t0) * 1000)
            log.error("collector_failed", ticker=ticker, source=self.source, error=str(e))
            err = (str(e) or type(e).__name__)[:1000]
            self.last_run_id = self._write_run(
                conn, ticker, job_id, "failed", 0, 0, err, duration_ms, since, None
            )
            return []

    def update_run_new_count(self, conn: sqlite3.Connection, n_new: int) -> None:
        """Record how many documents the caller actually inserted (N1)."""
        if self.last_run_id is None:
            return
        try:
            conn.execute("UPDATE collection_runs SET n_new = ? WHERE id = ?", (n_new, self.last_run_id))
            conn.commit()
        except sqlite3.Error as e:  # pragma: no cover - defensive
            log.warning("collection_run_new_count_failed", error=str(e))

    def _write_run(
        self,
        conn: sqlite3.Connection,
        ticker: str,
        job_id: str | None,
        status: str,
        n_fetched: int,
        n_new: int | None,
        error: str | None,
        duration_ms: int,
        window_start: str | None = None,
        window_end: str | None = None,
    ) -> int | None:
        try:
            cur = conn.execute(
                "INSERT INTO collection_runs (ticker, source, job_id, status, n_fetched, n_new, window_start, window_end, error, duration_ms) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (ticker, self.source, job_id, status, n_fetched, n_new, window_start, window_end, error, duration_ms),
            )
            conn.commit()
            return cur.lastrowid
        except sqlite3.IntegrityError:
            # FK on job_id — retry without job_id so never-raise holds even if caller passed unknown job_id
            try:
                cur = conn.execute(
                    "INSERT INTO collection_runs (ticker, source, job_id, status, n_fetched, n_new, window_start, window_end, error, duration_ms) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (ticker, self.source, None, status, n_fetched, n_new, window_start, window_end, error, duration_ms),
                )
                conn.commit()
                return cur.lastrowid
            except sqlite3.Error:
                # Last resort: ensure commit not left in transaction
                try:
                    conn.rollback()
                except sqlite3.Error:
                    log.exception("collection_rollback_failed", ticker=ticker)
                log.error("collection_runs_write_failed", ticker=ticker, source=self.source, status=status)
        return None

    @property
    def http(self):
        return get_http_client()
