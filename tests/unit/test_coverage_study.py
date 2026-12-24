import json
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from esg_lens.config import get_scoring_config
from scripts import coverage_study as study
from scripts.coverage_report import coverage, secondary, snapshots, summarize

END = datetime(2026, 12, 24, tzinfo=UTC)


def test_frozen_sample_preserves_initial_cohort_and_all_sectors():
    original = json.loads(study.ORIGINAL.read_text())["companies"]
    sample = study.companies()
    assert len(sample) == 150
    assert set(original) <= {c["ticker"] for c in sample}
    assert sum(r["score"] is None for r in original.values()) == 11
    assert {c["sector"] for c in sample} == {
        "Technology", "Financial Services", "Healthcare", "Energy", "Real Estate",
        "Consumer Discretionary", "Consumer Defensive", "Industrials", "Utilities",
        "Materials", "Communication Services",
    }


def test_historical_query_uses_registered_aliases(db_conn):
    xom = next(c for c in study.companies() if c["ticker"] == "XOM")
    study.register(db_conn, xom)
    study.register(db_conn, xom)
    feed = study.StudyFeed("history", END)
    feed.conn = db_conn
    query = feed.query("XOM")
    assert '"ExxonMobil"' in query and '"Exxon Mobil"' in query
    assert "after:2025-12-24 before:2026-09-26" in query
    assert "when:90d" in study.GoogleNewsCollector().query("XOM")


def test_coverage_preserves_null_and_zero():
    assert coverage([0, None, 50]) == {"total": 3, "scored": 2, "missing": 1}
    records = [{"sector": sector, "baseline": None, "final": score,
                "gdelt_bulk": None, "sec_litigation": None}
               for sector, score in [("Energy", 0), ("Materials", None)]]
    report = summarize(records)
    assert report["All"]["final"]["scored"] == 1
    assert report["All"]["gdelt_bulk"]["missing"] == 2
    assert report["Energy"]["final"]["scored"] == 1


def test_source_errors_are_not_missing_scores(tmp_path):
    source = tmp_path / "secondary.jsonl"
    source.write_text('{"config":"x"}\n{"ticker":"ABC","cik":"1","gdelt_bulk":{"errors":["failed"]}}')
    with pytest.raises(ValueError, match="failure"):
        secondary(source, [{"ticker": "ABC"}], "x")


async def test_empty_study_retries_all_stages_and_resumes(db_conn, monkeypatch):
    company = study.companies()[0]
    calls = []

    async def collect(*args):
        calls.append("baseline")
        return []

    async def supplement(conn, ticker, topic, end):
        calls.append(topic)

    monkeypatch.setattr(study, "collect", collect)
    monkeypatch.setattr(study, "supplement", supplement)
    monkeypatch.setattr(study, "model_registry", SimpleNamespace(warm=lambda: None))
    monkeypatch.setattr(study, "SignalPipeline", lambda *args: SimpleNamespace(
        sources={}, persist=lambda *args: None))
    for _ in range(2):
        await study.study(db_conn, END, [company], {})
    assert calls == ["baseline", *study.TOPICS]
    stages, evidence = snapshots(db_conn, company["ticker"], get_scoring_config().config_hash,
                                 END.isoformat(), False)
    assert all(row["score"] is None for row in stages.values())
    assert evidence == []
