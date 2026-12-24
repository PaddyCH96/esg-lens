"""Independent, point-in-time coverage by secondary feed. Run from repo root."""
import asyncio
import json
from contextlib import closing
from datetime import UTC, datetime, timedelta
from tempfile import TemporaryDirectory

from esg_lens.collectors.edgar import EdgarCollector
from esg_lens.config import get_scoring_config
from esg_lens.db.engine import get_connection, init_db
from esg_lens.jobs.runner import collect
from esg_lens.nlp.pipeline import SignalPipeline
from esg_lens.nlp.registry import model_registry
from scripts.coverage_study import companies, register, score


async def observe(conn, sample):
    model_registry.warm()
    config = get_scoring_config()
    pipeline = SignalPipeline(model_registry, config)
    edgar = EdgarCollector()
    end = datetime.now(UTC)
    start = end - timedelta(days=90)
    print("OBS", json.dumps({"end": end.isoformat(), "config": config.config_hash}))
    for company in sample:
        ticker = company["ticker"]
        register(conn, company)
        if ticker == "IBM":  # The litigation feed requires at least four characters.
            with conn:
                conn.execute("INSERT INTO company_aliases(ticker,alias,alias_type) "
                             "VALUES('IBM','International Business Machines','legal')")
        result = {"ticker": ticker, "cik": await edgar.get_cik(ticker)}
        for source in ("gdelt_bulk", "sec_litigation"):
            errors = await collect(conn, ticker, start.date().isoformat(), [source], None, False)
            if errors:
                result[source] = {"errors": errors}
                continue
            row = score(conn, company, 90, pipeline, config, end, source)
            docs = conn.execute(
                "SELECT * FROM raw_documents WHERE ticker=? AND source=? AND "
                "julianday(published_at) BETWEEN julianday(?) AND julianday(?) ORDER BY id",
                (ticker, source, start.isoformat(), end.isoformat()),
            )
            result[source] = {"score": row["composite_score"], "documents": [
                [d["content_hash"], d["published_at"], json.loads(d["raw_json"]).get("archive")]
                for d in docs
            ]}
        print("OBS", json.dumps(result), flush=True)


if __name__ == "__main__":
    with TemporaryDirectory() as directory, closing(get_connection(init_db(f"{directory}/study.db"))) as database:
        asyncio.run(observe(database, companies()))
