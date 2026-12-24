"""Compare held-out ratings against a selected score configuration, read only."""

import argparse
import csv
import json
import math
import re
import sqlite3
from contextlib import closing
from datetime import UTC, date, datetime
from pathlib import Path
from urllib.parse import urlsplit

from scripts.benchmark_stats import analyze

FIELDS = {"ticker", "score", "provider", "as_of", "higher_is_better", "source_url"}


def load_ratings(path):
    ratings = []
    seen = set()
    with Path(path).open(newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        if not FIELDS.issubset(reader.fieldnames or []):
            raise ValueError(f"Expected columns {sorted(FIELDS)}")
        for row in reader:
            if None in row or any(v is None for v in row.values()):
                raise ValueError("Malformed CSV row")
            ticker = row["ticker"].strip().upper()
            score = float(row["score"])
            direction = row["higher_is_better"].strip().lower()
            if (
                not re.fullmatch(r"[A-Z][A-Z0-9.-]{0,14}", ticker)
                or not math.isfinite(score)
                or direction not in ("true", "false")
            ):
                raise ValueError("Ratings require ticker, finite score and true/false direction")
            date.fromisoformat(row["as_of"])
            url = urlsplit(row["source_url"])
            if (
                not row["provider"].strip()
                or url.scheme not in ("https", "http")
                or not url.hostname
            ):
                raise ValueError("Ratings require provider and source URL")
            if ticker in seen:
                raise ValueError(f"Duplicate rating for {ticker}")
            seen.add(ticker)
            ratings.append(
                {**row, "ticker": ticker, "score": score, "higher_is_better": direction == "true"}
            )
    cohorts = {(r["provider"], r["higher_is_better"], r.get("scale")) for r in ratings}
    if len(cohorts) != 1:
        raise ValueError("Use one provider and scale direction per report")
    return ratings


def utc_day(value):
    stamp = datetime.fromisoformat(value)
    return stamp.astimezone(UTC).date() if stamp.tzinfo else stamp.date()


def evaluate(scores, ratings, config_hash, continuous=False):
    pairs, excluded = [], {}
    ciks = [r["cik"] for r in ratings if r.get("cik")]
    if len(set(ciks)) != len(ciks) or any(not re.fullmatch(r"[0-9]{10}", c) for c in ciks):
        raise ValueError("Require distinct, zero-padded CIKs")
    if len({(r["provider"], r["higher_is_better"], r.get("scale")) for r in ratings}) > 1:
        raise ValueError("Use one comparable scale")
    if len({r["ticker"] for r in ratings}) != len(ratings):
        raise ValueError("Duplicate ticker")
    matched_ciks = set()
    rated = {r["ticker"] for r in ratings}
    for ticker in scores.keys() - rated:
        excluded[ticker] = "no external rating"
    for rating in ratings:
        ticker = rating["ticker"]
        row = scores.get(ticker)
        if not row:
            excluded[ticker] = "no issuer for selected configuration"
        elif rating.get("cik") and rating["cik"] != row.get("cik"):
            excluded[ticker] = "CIK mismatch"
        elif row["status"] != "ok" or row["composite_score"] is None:
            excluded[ticker] = "no eligible composite"
        else:
            age = (utc_day(row["window_end"]) - date.fromisoformat(rating["as_of"])).days
            if not 0 <= age <= 365:
                excluded[ticker] = "future rating" if age < 0 else "stale rating"
                continue
            if row.get("cik"):
                if row["cik"] in matched_ciks:
                    raise ValueError("Multiple securities map to one issuer")
                matched_ciks.add(row["cik"])
            pairs.append(
                {
                    **rating,
                    "composite": row["composite_score"],
                    "sector": row["sector"] or "Unknown",
                    "confidence": row["confidence"],
                    "computed_at": row["computed_at"],
                    "window_end": row["window_end"],
                    "cohort": row.get("cohort", "database"),
                    "age_days": age,
                }
            )
    stats = analyze(pairs, continuous)
    return {
        "required_pairs": 50,
        "paired_count": len(pairs),
        "config_hash": config_hash,
        "spearman_higher_is_better": stats["spearman"],
        "complete": len(pairs) >= 50 and stats["spearman"] is not None,
        "missing_tickers": sorted(excluded),
        "exclusions": dict(sorted(excluded.items())),
        "statistics": stats,
        "pairs": pairs,
    }


def benchmark(conn, ratings, config_hash=None, continuous=False):
    if config_hash is None:
        configs = conn.execute("SELECT DISTINCT config_hash FROM esg_scores").fetchall()
        if len(configs) != 1:
            raise ValueError("Select a scoring configuration")
        config_hash = configs[0][0]
    rows = conn.execute(
        """
        SELECT s.*, c.sector, c.cik FROM esg_scores s JOIN companies c USING(ticker)
        WHERE s.config_hash=? ORDER BY julianday(s.window_end), s.id""",
        (config_hash,),
    )
    return evaluate({r["ticker"]: dict(r) for r in rows}, ratings, config_hash, continuous)


def main():
    from scripts.benchmark_charts import render

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ratings", type=Path, required=True)
    parser.add_argument("--config-hash", required=True)
    parser.add_argument("--continuous", action="store_true", help="Also report Pearson")
    parser.add_argument("--db-path", type=Path, default=Path("data/esg_lens.db"))
    parser.add_argument("--output", type=Path, default=Path("benchmark.json"))
    args = parser.parse_args()
    with closing(sqlite3.connect(args.db_path.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        result = benchmark(conn, load_ratings(args.ratings), args.config_hash, args.continuous)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    if result["paired_count"] >= 2:
        render(result, args.output.with_suffix(".svg"))
    print(
        json.dumps({k: v for k, v in result.items() if k not in ("pairs", "statistics")}, indent=2)
    )
    return 0 if result["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
