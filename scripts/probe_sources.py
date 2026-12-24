"""Run actual collectors against a disposable database and print aggregate evidence only."""

import argparse
import asyncio
import json
import tempfile
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import monotonic

from esg_lens.collectors.http import get_http_client
from esg_lens.config import settings
from esg_lens.db.engine import get_connection, init_db
from esg_lens.db.repositories import CompanyRepo
from esg_lens.jobs.runner import collect


def result(row):
    if row["status"] in {"failed", "partial"}:
        return row["status"]
    if row["source"] == "yfinance":
        return "metadata_" + row["status"]
    return "documents" if row["n_fetched"] else "empty"


def verify_observations(observations):
    """Require usable news even when DOC is unreachable, and verify selected feeds."""
    problems = []
    for row in observations:
        source = row["source"]
        mode = row["mode"]
        label = f"{row['ticker']} {source} {mode}"
        if source == "gdelt":
            # DOC timeouts are expected. Google News and GKG are checked independently.
            continue
        if source == "yfinance":
            expected = "cached" if mode in ("combined", "repeat") else "ok"
            if row["status"] != expected:
                problems.append(f"{label} expected {expected}")
        elif row["status"] != "ok":
            problems.append(f"{label} {row['status']}")
        elif source == "gdelt_bulk" and not row.get("usable_headlines"):
            problems.append(f"{label} unreadable batch")
        elif source == "google_rss" and not row["n_fetched"]:
            problems.append(f"{label} no headlines")
        elif mode == "repeat" and row["n_new"] != 0:
            problems.append(f"{label} repeated collection inserted documents")
    if problems:
        raise RuntimeError("Provider verification failed: " + ", ".join(problems))


async def probe(folder, sources, *, verify=False):
    previous_cache = settings.CACHE_DIR
    settings.CACHE_DIR = str(folder / "cache")
    try:
        observations = await run_checks(folder, sources)
        if verify:
            verify_observations(observations)
    finally:
        settings.CACHE_DIR = previous_cache
        await get_http_client().aclose()


async def run_checks(folder, sources):
    observations = []
    since = (datetime.now(UTC) - timedelta(days=90)).date().isoformat()
    db = init_db(folder / "probe.db")
    with closing(get_connection(db)) as conn:
        # Seed issuer identities only. No Yahoo cache or evidence is preloaded.
        for symbol, name in (("AAPL", "Apple Inc."), ("XOM", "ExxonMobil Holdings Corporation")):
            CompanyRepo(conn).upsert(symbol, name)
        conn.execute(
            "INSERT INTO company_aliases(ticker,alias,alias_type) VALUES(?,?,?)",
            ("XOM", "Exxon Mobil", "brand"),
        )
        conn.commit()
        modes = [("single", [s]) for s in sources]
        modes.extend([("combined", sources), ("repeat", sources)])
        if "yfinance" in sources:
            modes.append(("refresh", ["yfinance"]))
        for mode, selected in modes:
            for ticker in ("AAPL", "XOM"):
                before = conn.execute("SELECT coalesce(max(id),0) FROM collection_runs").fetchone()[
                    0
                ]
                start = monotonic()
                await collect(conn, ticker, since, selected, None, mode == "refresh")
                elapsed = round(monotonic() - start, 2)
                rows = conn.execute(
                    "SELECT source, status, n_fetched, n_new, ran_at, duration_ms FROM collection_runs "
                    "WHERE id>? AND ticker=? ORDER BY id",
                    (before, ticker),
                ).fetchall()
                if sorted(r["source"] for r in rows) != sorted(selected):
                    raise RuntimeError("Missing or unexpected provider attempts")
                for row in rows:
                    detail = (
                        conn.execute(
                            "SELECT error FROM collection_runs WHERE source=? AND ticker=? ORDER BY id DESC LIMIT 1",
                            (row["source"], ticker),
                        ).fetchone()[0]
                        or ""
                    )
                    category = next(
                        (
                            key
                            for key in (
                                "429",
                                "403",
                                "401",
                                "502",
                                "503",
                                "504",
                                "budget",
                                "rejected",
                                "incomplete",
                                "Metadata unavailable",
                                "timed out",
                                "ConnectTimeout",
                                "ReadTimeout",
                                "TimeoutError",
                                "GKG",
                                "YFRateLimitError",
                                "HTTPError",
                                "JSONDecodeError",
                                "TypeError",
                                "ConnectionError",
                                "ProxyError",
                                "SSLError",
                            )
                            if key in detail
                        ),
                        "other" if detail else None,
                    )
                    extra = {}
                    if row["source"] == "gdelt_bulk" and row["status"] == "ok":
                        _, archive, records = get_http_client().gkg_snapshot
                        extra = {"archive": archive, "usable_headlines": len(records)}
                    observation = (
                        dict(row)
                        | extra
                        | {
                            "ticker": ticker,
                            "mode": mode,
                            "outcome": result(row),
                            "batch_seconds": elapsed,
                            "error_category": category,
                        }
                    )
                    observations.append(observation)
                    print("PROBE " + json.dumps(observation), flush=True)
        if "edgar" in sources:
            # XOM moved to ExxonMobil Holdings on 2026-07-01. See the SEC validation note.
            for symbol, expected in (("AAPL", "0000320193"), ("XOM", "0002115436")):
                filings = conn.execute(
                    "SELECT filing_type, filing_section, raw_json FROM raw_documents "
                    "WHERE ticker=? AND source='edgar'",
                    (symbol,),
                ).fetchall()
                if not filings or any(
                    json.loads(row["raw_json"])["cik"] != expected for row in filings
                ):
                    raise RuntimeError("SEC issuer mismatch or missing filings")
                print(
                    "PROBE "
                    + json.dumps(
                        {
                            "ticker": symbol,
                            "source": "edgar_identity",
                            "expected_cik": expected,
                            "documents": len(filings),
                            "forms": sorted({r["filing_type"] for r in filings}),
                            "sections": sorted(
                                {r["filing_section"] for r in filings if r["filing_section"]}
                            ),
                        }
                    )
                )
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert not conn.execute("PRAGMA foreign_key_check").fetchall()
    return observations


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--sec", action="store_true", help="Include SEC with a real USER_AGENT")
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Fail on missing fallback coverage or failed providers",
    )
    args = parser.parse_args()
    providers = ["google_rss", "yfinance", "gdelt_bulk", "gdelt"]
    if args.sec:
        if "example." in settings.USER_AGENT or ".test" in settings.USER_AGENT:
            parser.error("Set a real SEC contact in USER_AGENT")
        providers.extend(["edgar", "sec_litigation"])
    with tempfile.TemporaryDirectory() as root:
        asyncio.run(probe(Path(root), providers, verify=args.verify))
