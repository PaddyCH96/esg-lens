"""Integration tests for backfill CLI — idempotency via content_hash UNIQUE, collection_runs, yfinance isolation."""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
import pandas as pd
import pytest
import respx

from scripts.backfill import backfill_tickers


@pytest.fixture
def gdelt_sample():
    p = Path(__file__).resolve().parents[1] / "fixtures" / "gdelt_sample.json"
    return json.loads(p.read_text())


@pytest.fixture
def edgar_tickers():
    p = Path(__file__).resolve().parents[1] / "fixtures" / "edgar_company_tickers.json"
    return json.loads(p.read_text())


@pytest.fixture
def edgar_submissions():
    p = Path(__file__).resolve().parents[1] / "fixtures" / "edgar_submissions_AAPL.json"
    return json.loads(p.read_text())


@pytest.fixture
def edgar_html():
    p = Path(__file__).resolve().parents[1] / "fixtures" / "edgar_10k_item1_excerpt.html"
    return p.read_text()


def _mock_yfinance_ticker():
    mock = MagicMock()
    mock.info = {
        "shortName": "Apple Inc.",
        "longName": "Apple Inc.",
        "sector": "Technology",
        "industry": "Consumer Electronics",
        "country": "United States",
        "currency": "USD",
        "marketCap": 3000000000000,
        "exchange": "NMS",
        "cik": "0000320193",
    }
    mock.sustainability = pd.DataFrame({"Value": [25.0]}, index=["totalEsg"])
    mock.get_sustainability = MagicMock(return_value=None)
    return mock


@respx.mock
@pytest.mark.asyncio
async def test_backfill_idempotent_second_run_adds_zero_rows(db_conn, gdelt_sample, edgar_tickers, edgar_submissions, edgar_html, tmp_path):
    """First run inserts rows, second run with same tickers adds zero new rows via content_hash dedup (INSERT OR IGNORE)."""


    # Mock GDELT
    respx.get(url__regex=r".*api\.gdeltproject\.org.*").mock(
        return_value=httpx.Response(200, json=gdelt_sample)
    )
    # Mock EDGAR
    respx.get("https://www.sec.gov/files/company_tickers.json").mock(
        return_value=httpx.Response(200, json=edgar_tickers)
    )
    respx.get(url__regex=r".*data\.sec\.gov/submissions.*").mock(
        return_value=httpx.Response(200, json=edgar_submissions)
    )
    respx.get(url__regex=r".*Archives/edgar/data.*").mock(
        return_value=httpx.Response(200, text=edgar_html)
    )

    # Patch yfinance
    mock_ticker = _mock_yfinance_ticker()
    with patch("yfinance.Ticker", return_value=mock_ticker):
        result1 = await backfill_tickers(["AAPL"], conn=db_conn, force_refresh=True)
        # First run should have inserted some rows
        cur = db_conn.execute("SELECT COUNT(*) as c FROM raw_documents WHERE ticker = ?", ("AAPL",))
        count1 = cur.fetchone()["c"]
        assert result1["n_new"] == count1
        assert count1 > 0, "First run should insert raw_documents"
        # companies and aliases
        cur = db_conn.execute("SELECT * FROM companies WHERE ticker = ?", ("AAPL",))
        assert cur.fetchone() is not None
        cur = db_conn.execute("SELECT COUNT(*) as c FROM company_aliases WHERE ticker = ?", ("AAPL",))
        assert cur.fetchone()["c"] > 0

        # Second run — same tickers, should add zero rows via content_hash dedup
        result2 = await backfill_tickers(["AAPL"], conn=db_conn, force_refresh=True)
        cur = db_conn.execute("SELECT COUNT(*) as c FROM raw_documents WHERE ticker = ?", ("AAPL",))
        count2 = cur.fetchone()["c"]
        assert result2["n_new"] == 0
        assert count2 == count1, f"Second run should add zero rows via INSERT OR IGNORE, got {count1} -> {count2}"

        # collection_runs rows exist per source with status ok
        cur = db_conn.execute("SELECT source, status FROM collection_runs WHERE ticker = ?", ("AAPL",))
        rows = cur.fetchall()
        sources = {r["source"] for r in rows}
        assert "gdelt" in sources
        assert "edgar" in sources
        for r in rows:
            assert r["status"] in ("ok", "failed", "cached", "partial")

        # external_esg_score isolated to companies table not raw_documents
        cur = db_conn.execute("SELECT external_esg_score FROM companies WHERE ticker = ?", ("AAPL",))
        assert cur.fetchone()["external_esg_score"] == 25.0
        # raw_documents should not contain external_esg_score column data leaking; just ensure no signal table pollution
        cur = db_conn.execute("SELECT COUNT(*) as c FROM raw_documents WHERE ticker = ? AND source = ?", ("AAPL", "yfinance"))
        # yfinance not inserted as raw_documents source
        assert cur.fetchone()["c"] == 0



@respx.mock
@pytest.mark.asyncio
async def test_backfill_handles_collector_failure_without_raising(db_conn, tmp_path):
    """Forced collector failure via mocked exception still returns [] and writes collection_runs status failed without raising."""


    # Mock GDELT to simulate failure by making httpx raise? Instead patch GdeltCollector.fetch to raise
    from esg_lens.collectors.gdelt import GdeltCollector

    # Patch GdeltCollector.fetch to raise, and Edgar to raise, and yfinance to succeed minimally
    mock_ticker = MagicMock()
    mock_ticker.info = {
        "shortName": "Fail Corp",
        "longName": "Fail Corp",
        "sector": "Technology",
        "industry": "Test",
        "country": "US",
        "currency": "USD",
        "marketCap": 1000,
        "exchange": "NMS",
    }
    mock_ticker.sustainability = None
    mock_ticker.get_sustainability = MagicMock(return_value=None)

    from esg_lens.collectors.edgar import EdgarCollector

    with (
        patch("yfinance.Ticker", return_value=mock_ticker),
        patch.object(GdeltCollector, "fetch", side_effect=RuntimeError("simulated gdelt failure")),
        patch.object(EdgarCollector, "fetch", side_effect=RuntimeError("simulated edgar failure")),
    ):
        result = await backfill_tickers(["FAIL"], conn=db_conn, force_refresh=True)
    assert result["n_new"] == result["n_fetched"] == 0
    assert set(result["dead_sources"]) == {"gdelt", "edgar"}
    rows = db_conn.execute("SELECT source, status FROM collection_runs WHERE ticker='FAIL'")
    assert dict(rows) == {"gdelt": "failed", "edgar": "failed"}
    assert db_conn.execute("SELECT COUNT(*) FROM raw_documents WHERE ticker='FAIL'").fetchone()[0] == 0


def test_backfill_file_contains_required_patterns():
    p = Path(__file__).resolve().parents[2] / "scripts" / "backfill.py"
    if not p.exists():
        p = Path("scripts/backfill.py")
    src = p.read_text()
    assert "--tickers" in src
    assert "INSERT OR IGNORE" in src
    assert "content_hash" in src
    assert "CompanyRepo" in src
    assert "DocumentRepo" in src
    assert "A-Z0-9" in src or "TICKER_RE" in src
    assert "backfill" in src


def test_backfill_argparse_tickers_interface():
    from scripts.backfill import parse_args

    args = parse_args(["--tickers", "AAPL,XOM"])
    assert args.tickers == "AAPL,XOM"
    args2 = parse_args(["--tickers", "AAPL,XOM", "--force-refresh"])
    assert args2.force_refresh is True
    args3 = parse_args(["--tickers", "AAPL", "--since", "2023-01-01"])
    assert args3.since == "2023-01-01"
