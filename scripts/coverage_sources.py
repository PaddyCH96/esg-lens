"""Independent, point-in-time coverage by secondary feed. Run from repo root."""
import asyncio
import csv
import json
from contextlib import closing
from datetime import UTC, datetime, timedelta

from esg_lens.collectors.edgar import EdgarCollector
from esg_lens.config import get_scoring_config
from esg_lens.db.engine import get_connection, init_db
from esg_lens.db.repositories import CompanyRepo
from esg_lens.db.scoring import store_score
from esg_lens.jobs.runner import collect
from esg_lens.nlp.pipeline import SignalPipeline
from esg_lens.nlp.registry import model_registry


async def observe(conn):
    with open("config/coverage.csv") as stream:
        sample = list(csv.DictReader(stream))
    model_registry.warm()
    config = get_scoring_config()
    pipeline = SignalPipeline(model_registry, config)
    edgar = EdgarCollector()
    end = datetime.now(UTC)
    start = end - timedelta(days=90)
    print("OBS", json.dumps({"end": end.isoformat(), "config": config.config_hash}))
    for company in sample:
        ticker = company["ticker"]
        aliases = list(filter(None, company["aliases"].split("|")))
        CompanyRepo(conn).upsert(ticker, company["name"], sector=company["sector"])
        with conn:
            conn.executemany("INSERT INTO company_aliases(ticker,alias,alias_type) VALUES(?,?,'common')",
                             [(ticker, alias) for alias in aliases])
        result = {"ticker": ticker, "cik": await edgar.get_cik(ticker)}
        for source in ("gdelt_bulk", "sec_litigation"):
            errors = await collect(conn, ticker, start.date().isoformat(), [source], None, False)
            if errors:
                result[source] = {"errors": errors}
                continue
            docs = conn.execute(
                "SELECT * FROM raw_documents WHERE ticker=? AND source=? AND "
                "julianday(published_at) BETWEEN julianday(?) AND julianday(?) ORDER BY id",
                (ticker, source, start.isoformat(), end.isoformat()),
            ).fetchall()
            pipeline.persist(conn, docs, [company["name"], *aliases], end)
            key = store_score(conn, ticker, docs, start, end, config, None, pipeline.sources)
            score = conn.execute("SELECT composite_score FROM esg_scores WHERE id=?", (key,)).fetchone()[0]
            result[source] = {"score": score, "documents": [
                [d["content_hash"], d["published_at"], json.loads(d["raw_json"]).get("archive")]
                for d in docs
            ]}
        print("OBS", json.dumps(result), flush=True)


if __name__ == "__main__":
    with closing(get_connection(init_db("data/secondary.db"))) as database:
        asyncio.run(observe(database))
