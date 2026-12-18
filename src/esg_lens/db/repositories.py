"""Minimal repository helpers — raw SQL, parameterised, no ORM."""

from __future__ import annotations

import sqlite3
from typing import Any


COMPANY_FIELDS = frozenset((
    'cik', 'sector', 'industry', 'country', 'exchange', 'market_cap', 'currency',
    'external_esg_score', 'external_esg_provider', 'metadata_json', 'fetched_at', 'updated_at',
))
DOCUMENT_FIELDS = frozenset((
    'ticker', 'source', 'doc_type', 'external_id', 'url', 'domain', 'title', 'body',
    'language', 'published_at', 'filing_type', 'filing_section', 'content_hash',
    'collected_at', 'raw_json',
))


def validate_fields(fields, allowed):
    if unknown := fields.keys() - allowed:
        raise ValueError(f"Unknown repository fields: {sorted(unknown)}")


class CompanyRepo:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def upsert(self, ticker: str, name: str, **fields: Any) -> None:
        validate_fields(fields, COMPANY_FIELDS)
        fields.setdefault("fetched_at", "")
        cols = ["ticker", "name", *fields]
        vals = [ticker.upper(), name, *fields.values()]
        placeholders = ",".join("?" for _ in cols)
        # SQLite UPSERT
        set_clause = ",".join(f"{c}=excluded.{c}" for c in cols if c != "ticker")
        sql = f"INSERT INTO companies ({','.join(cols)}) VALUES ({placeholders}) ON CONFLICT(ticker) DO UPDATE SET {set_clause}"
        self.conn.execute(sql, vals)
        self.conn.commit()

    def get(self, ticker: str) -> sqlite3.Row | None:
        cur = self.conn.execute("SELECT * FROM companies WHERE ticker = ?", (ticker.upper(),))
        return cur.fetchone()


class DocumentRepo:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def insert(self, **doc: Any) -> int | None:
        validate_fields(doc, DOCUMENT_FIELDS)
        try:
            cols = list(doc.keys())
            placeholders = ",".join("?" for _ in cols)
            sql = f"INSERT OR IGNORE INTO raw_documents ({','.join(cols)}) VALUES ({placeholders})"
            cur = self.conn.execute(sql, list(doc.values()))
            self.conn.commit()
            return cur.lastrowid if cur.rowcount else None
        except sqlite3.IntegrityError:
            return None
