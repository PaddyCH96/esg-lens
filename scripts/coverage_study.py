"""Measure live RSS coverage using the production collectors, signals and scores."""
import argparse
import asyncio
import csv
import hashlib
import json
from contextlib import closing
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from pathlib import Path

from esg_lens.collectors.rss import GoogleNewsCollector
from esg_lens.config import get_scoring_config
from esg_lens.db.engine import get_connection, init_db
from esg_lens.db.repositories import CompanyRepo, DocumentRepo
from esg_lens.db.scoring import store_score
from esg_lens.jobs.runner import collect
from esg_lens.nlp.pipeline import SignalPipeline
from esg_lens.nlp.registry import model_registry

SAMPLE = Path("config/coverage.csv")
ORIGINAL = Path("docs/validation/2026-12-18.json")
ROOT = Path("data/coverage")
TOPICS = {
    "history": "emissions OR pollution OR labor OR safety OR governance OR fraud",
    "workplace": "lawsuit OR discrimination OR union OR workers OR recall OR bribery",
    "environment": "climate OR carbon OR sustainability OR renewable OR waste OR water",
    "oversight": "board OR shareholder OR compensation OR ethics OR compliance OR settlement",
}


def companies():
    with SAMPLE.open() as source:
        rows = list(csv.DictReader(source))
    if len(rows) != 150 or len({r["ticker"] for r in rows}) != 150:
        raise ValueError("Expected 150 distinct issuers")
    return rows


def register(conn, company):
    ticker = company["ticker"]
    CompanyRepo(conn).upsert(ticker, company["name"], sector=company["sector"])
    with conn:
        conn.executemany(
            "INSERT OR IGNORE INTO company_aliases(ticker,alias,alias_type) VALUES(?,?,'common')",
            [(ticker, alias) for alias in company["aliases"].split("|") if alias],
        )


class StudyFeed(GoogleNewsCollector):
    def __init__(self, topic, end):
        self.topic = topic
        self.end = end

    def query(self, ticker):
        stop = self.end - timedelta(days=90) if self.topic == "history" else self.end
        start = self.end - timedelta(days=365 if self.topic == "history" else 90)
        return (f"{self.issuer_query(ticker)} ({TOPICS[self.topic]}) "
                f"after:{start.date()} before:{stop.date() + timedelta(days=1)}")


async def supplement(conn, ticker, topic, end):
    feed = StudyFeed(topic, end)
    since = (end - timedelta(days=365 if topic == "history" else 90)).date().isoformat()
    docs = await feed.safe_fetch(conn, ticker, since)
    run = conn.execute("SELECT status FROM collection_runs WHERE id=?", (feed.last_run_id,)).fetchone()
    if not run or run["status"] != "ok":
        raise RuntimeError(f"Collection failed for {ticker} {topic}")
    repo = DocumentRepo(conn)
    added = sum(repo.insert(**asdict(doc)) is not None for doc in docs)
    feed.update_run_new_count(conn, added)


def score(conn, company, days, pipeline, cfg, end, source="google_rss"):
    ticker = company["ticker"]
    aliases = [company["name"], *filter(None, company["aliases"].split("|"))]
    start = end - timedelta(days=days)
    documents = conn.execute(
        "SELECT * FROM raw_documents WHERE ticker=? AND source=? AND julianday(published_at) "
        "BETWEEN julianday(?) AND julianday(?) ORDER BY id",
        (ticker, source, start.isoformat(), end.isoformat()),
    ).fetchall()
    pipeline.persist(conn, documents, aliases, end)
    key = store_score(conn, ticker, documents, start, end, cfg, None, pipeline.sources)
    row = conn.execute("SELECT * FROM esg_scores WHERE id=?", (key,)).fetchone()
    print(ticker, days, len(documents), row["composite_score"], flush=True)
    return row


async def study(conn, end, sample, original):
    cfg = get_scoring_config()
    model_registry.warm()
    pipeline = SignalPipeline(model_registry, cfg)
    for company in sample:
        ticker = company["ticker"]
        register(conn, company)
        rows = conn.execute("SELECT * FROM esg_scores WHERE ticker=? ORDER BY id", (ticker,)).fetchall()
        if any(r["config_hash"] != cfg.config_hash or r["window_end"] != end.isoformat() for r in rows):
            raise ValueError("Study configuration or cutoff changed. Use a fresh directory.")
        if not rows:
            errors = await collect(conn, ticker, (end - timedelta(days=90)).date().isoformat(),
                                   ["google_rss"], None, False)
            if errors:
                raise RuntimeError(f"{ticker} {errors}")
            rows.append(score(conn, company, 90, pipeline, cfg, end))
        for index, topic in enumerate(TOPICS, 1):
            if index < len(rows):
                continue
            historical_gap = ticker in original and original[ticker]["score"] is None
            if rows[-1]["composite_score"] is not None and not (index == 1 and historical_gap):
                break
            await supplement(conn, ticker, topic, end)
            rows.append(score(conn, company, 365, pipeline, cfg, end))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT)
    args = parser.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    manifest = args.directory / "sample.sha256"
    digest = hashlib.sha256(SAMPLE.read_bytes()).hexdigest()
    if manifest.exists() and manifest.read_text() != digest:
        raise ValueError("Sample changed. Use a fresh directory.")
    manifest.write_text(digest)
    cutoff = args.directory / "end"
    if not cutoff.exists():
        cutoff.write_text(datetime.now(UTC).isoformat())
    end = datetime.fromisoformat(cutoff.read_text())
    with closing(get_connection(init_db(args.directory / "study.db"))) as conn:
        asyncio.run(study(conn, end, companies(), json.loads(ORIGINAL.read_text())["companies"]))


if __name__ == "__main__":
    main()
