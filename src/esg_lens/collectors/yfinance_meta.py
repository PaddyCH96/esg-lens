"""yfinance metadata provider — asyncio.to_thread, alias variants, external_esg_score isolation."""

from __future__ import annotations

import asyncio
import json
import math
import sqlite3
from datetime import UTC, datetime

import structlog
import yfinance as yf

from esg_lens.config import settings
from esg_lens.db.repositories import CompanyRepo

log = structlog.get_logger(__name__)

# Suffixes dropped for brand alias variant — must contain Inc., Corp., plc, Ltd. for acceptance checks
SUFFIXES = [
    " Inc.",
    " Inc",
    " Corp.",
    " Corp",
    " Corporation",
    " Incorporated",
    " plc",
    " PLC",
    " Ltd.",
    " Ltd",
    " Limited",
    " LLC",
    " LP",
    " Co.",
    " Co",
]


def alias_variants(legal_name: str | None, short_name: str | None) -> list[tuple[str, str]]:
    """Generate alias variants for company_aliases seeding.

    Takes legal name and shortName and generates set of (alias, alias_type) tuples
    with alias_type legal for legal_name, common for shortName differing,
    brand for base name with suffixes dropped (Inc./Corp./plc/Ltd. etc.) and
    also rstrip punctuation variant. Inserts via INSERT OR IGNORE into company_aliases.
    """
    variants: set[tuple[str, str]] = set()
    candidates: list[tuple[str, str]] = []
    if legal_name and legal_name.strip():
        candidates.append((legal_name.strip(), "legal"))
    if short_name and short_name.strip() and short_name.strip() != (legal_name or "").strip():
        candidates.append((short_name.strip(), "common"))
    # Also handle case where short_name == legal_name but we still want to seed one
    if not candidates and legal_name and legal_name.strip():
        candidates.append((legal_name.strip(), "legal"))

    for name, alias_type in candidates:
        variants.add((name, alias_type))
        base = name.strip()
        # brand variant dropping Inc. Corp. plc Ltd. etc.
        for suf in SUFFIXES:
            if base.endswith(suf):
                brand = base[: -len(suf)].strip()
                if brand:
                    variants.add((brand, "brand"))
                break
        # also rstrip punctuation variant
        stripped = base.rstrip(".,")
        if stripped != base and stripped:
            variants.add((stripped, "brand"))
        # Also handle dropping trailing dot even if not suffix matched
        # e.g., "Apple Inc." -> "Apple Inc" already handled via suffix, but also brand without suffix
        # For generic brand without suffix list, we still add stripped as brand if different
        # Ensure we don't duplicate

    return list(variants)


def _external_rating(sustainability):
    """Only accept an explicitly labelled, finite total ESG rating."""
    if isinstance(sustainability, dict):
        items = sustainability.items()
    elif hasattr(sustainability, "iterrows"):
        items = sustainability.iterrows()
    else:
        return None
    for key, value in items:
        if str(key).casefold() != "totalesg":
            continue
        try:
            rating = float(value.iloc[0] if hasattr(value, "iloc") else value)
        except (IndexError, TypeError, ValueError, OverflowError):
            return None
        return rating if math.isfinite(rating) else None
    return None


class YFinanceMetadataProvider:
    """yfinance metadata provider using asyncio.to_thread to avoid blocking event loop.

    Does NOT use http client for yfinance; uses asyncio.to_thread wrapping yfinance Ticker.
    Provides async fetch_yfinance_metadata(ticker, conn) with 15s timeout, graceful None
    degradation, alias seeding, and external_esg_score isolation to companies only.
    """

    async def fetch_yfinance_metadata(
        self,
        ticker: str,
        conn: sqlite3.Connection,
        force_refresh: bool = False,
    ) -> dict | None:
        """Fetch yfinance metadata for ticker and upsert into companies + company_aliases.

        Cached metadata is reused until expiry unless forced. A missing rating
        does not prevent the company name and aliases from being stored.
        """
        ticker_up = ticker.upper()
        existing = CompanyRepo(conn).get(ticker_up)
        if existing and not force_refresh and existing['metadata_json'] and existing['fetched_at']:
            try:
                fetched = datetime.fromisoformat(existing['fetched_at'])
                if fetched.tzinfo is None:
                    fetched = fetched.replace(tzinfo=UTC)
                age = (datetime.now(UTC) - fetched).total_seconds()
                if 0 <= age < settings.METADATA_TTL_DAYS * 86400:
                    return {'info': json.loads(existing['metadata_json']), 'sustainability': None,
                            'external_esg_score': existing['external_esg_score'], 'cached': True}
            except (ValueError, TypeError):
                pass

        def _sync_fetch():
            ticker_data = yf.Ticker(ticker_up)
            info = ticker_data.info or {}
            if not info:
                return {}, None
            try:
                sust = getattr(ticker_data, "sustainability", None)
                if sust is None:
                    sust = getattr(ticker_data, "get_sustainability", None)
                if callable(sust):
                    sust = sust()
            except Exception as exc:  # noqa: BLE001 - optional third-party rating must not discard metadata
                log.warning("yfinance_rating_unavailable", ticker=ticker_up, reason=type(exc).__name__)
                sust = None
            return info, sust

        try:
            info, sust = await asyncio.wait_for(asyncio.to_thread(_sync_fetch), timeout=15)
        except TimeoutError:
            self.failure = "TimeoutError"
            log.warning("yfinance_timeout", ticker=ticker_up)
            return None
        except Exception as e:  # noqa: BLE001 - provider errors must not leak URLs or stop the job
            self.failure = type(e).__name__
            log.warning("yfinance_fetch_failed", ticker=ticker_up, reason=self.failure)
            return None

        if not info or (not info.get("shortName") and not info.get("longName")):
            log.warning("yfinance_no_info", ticker=ticker_up)
            return None

        # Extract fields for CompanyRepo upsert
        name = info.get("shortName") or info.get("longName") or ticker_up
        sector = info.get("sector")
        industry = info.get("industry")
        country = info.get("country")
        currency = info.get("currency")
        market_cap = info.get("marketCap")
        exchange = info.get("exchange")
        cik_raw = info.get("cik")
        cik = str(cik_raw).zfill(10) if cik_raw else None

        external_esg_score = _external_rating(sust)
        external_esg_provider = "yfinance" if external_esg_score is not None else None

        # Upsert into companies via CompanyRepo — external_esg_score isolated to companies never to signals
        repo = CompanyRepo(conn)
        now = datetime.now(UTC).isoformat()
        fields: dict = {}
        if sector:
            fields["sector"] = sector
        if industry:
            fields["industry"] = industry
        if country:
            fields["country"] = country
        if currency:
            fields["currency"] = currency
        if market_cap is not None:
            try:
                fields["market_cap"] = int(market_cap)
            except (ValueError, TypeError, OverflowError):
                log.warning("invalid_market_cap", ticker=ticker_up)
        if exchange:
            fields["exchange"] = exchange
        if cik:
            fields["cik"] = cik
        if external_esg_score is not None:
            fields["external_esg_score"] = external_esg_score
            fields["external_esg_provider"] = external_esg_provider
        fields["metadata_json"] = json.dumps(info)
        fields["fetched_at"] = now
        fields["updated_at"] = now

        try:
            repo.upsert(ticker_up, name, **fields)
        except sqlite3.Error as e:
            log.warning("yfinance_company_upsert_failed", ticker=ticker_up, error=str(e))
            return None

        # alias seeding via helper alias_variants — insert via INSERT OR IGNORE into company_aliases
        legal_name = info.get("longName") or name
        short_name = info.get("shortName")
        variants = alias_variants(legal_name, short_name)
        try:
            with conn:
                conn.executemany(
                    "INSERT OR IGNORE INTO company_aliases (ticker, alias, alias_type) VALUES (?,?,?)",
                    [(ticker_up, alias, alias_type) for alias, alias_type in variants],
                )
        except sqlite3.Error:
            log.exception("alias_insert_failed", ticker=ticker_up)
            return None

        return {
            "info": info,
            "sustainability": sust,
            "external_esg_score": external_esg_score,
        }

    # Backwards compat alias
    async def fetch_and_store(self, ticker: str, conn: sqlite3.Connection, force_refresh: bool = False):
        return await self.fetch_yfinance_metadata(ticker, conn, force_refresh=force_refresh)


# Legacy collector alias for backwards compatibility
YFinanceCollector = YFinanceMetadataProvider
yfinance_collector = YFinanceMetadataProvider()

# Also expose CompanyMetadata dataclass for legacy import path
from dataclasses import dataclass


@dataclass
class CompanyMetadata:
    ticker: str
    name: str
    sector: str | None = None
    industry: str | None = None
    country: str | None = None
    market_cap: int | None = None
    currency: str | None = None
    cik: str | None = None

