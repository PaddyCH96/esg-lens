import io
import zipfile
from types import SimpleNamespace

import httpx
import pytest

from esg_lens.collectors.gdelt_bulk import ROOT, GdeltBulkCollector, manifest
from esg_lens.db.repositories import CompanyRepo


def archive():
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as output:
        rows = []
        for title in ["Apple Inc. cuts emissions", "Other firm", "Apple Inc. cuts emissions"]:
            fields = [""] * 27
            fields[1:5] = ["20261222010000", "1", "example.org", "https://example.org/story"]
            fields[26] = f"<PAGE_TITLE>{title}</PAGE_TITLE>"
            rows.append("\t".join(fields))
        output.writestr("batch.csv", "\n".join(rows))
    return stream.getvalue()


@pytest.mark.asyncio
async def test_bulk_filters_reuses_batch_and_pins_archive_host(monkeypatch, db_conn):
    payload = archive()
    calls = []
    name = "20261222010000.gkg.csv.zip"

    async def get(url, **kwargs):
        calls.append(url)
        if url.endswith("lastupdate.txt"):
            return httpx.Response(200, text=f"{len(payload)} ignored http://other.invalid/{name}")
        return httpx.Response(200, content=payload)

    CompanyRepo(db_conn).upsert("AAPL", "Apple Inc.")
    monkeypatch.setattr(GdeltBulkCollector, "http", SimpleNamespace(get=get))
    collector = GdeltBulkCollector()
    docs = await collector.safe_fetch(db_conn, "AAPL", "2026-12-01")
    assert [(d.source, d.title) for d in docs] == [("gdelt_bulk", "Apple Inc. cuts emissions")]
    assert not await collector.safe_fetch(db_conn, "AAPL", "2026-12-23")
    assert calls == [ROOT + "lastupdate.txt", ROOT + name]
    with pytest.raises(ValueError):
        manifest(f"9999999999 ignored https://example.org/{name}")


@pytest.mark.asyncio
async def test_connection_timeout_skips_doc_for_rest_of_job(db_conn, monkeypatch):
    from esg_lens.collectors.gdelt import GdeltCollector
    from esg_lens.jobs.runner import enqueue

    job, _ = enqueue(db_conn, ["AAPL", "XOM"], False)
    db_conn.execute("INSERT INTO collection_runs(job_id,ticker,source,status,error) "
                    "VALUES(?,'AAPL','gdelt','failed','ConnectTimeout')", (job,))
    collector = GdeltCollector()
    collector.conn = db_conn
    with pytest.raises(RuntimeError, match="DOC unavailable"):
        await collector.fetch("XOM", job_id=job)
