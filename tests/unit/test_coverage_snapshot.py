"""Recompute every published RSS score from the text-free evidence ledger."""
import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path

import pytest

from esg_lens.config import get_scoring_config
from esg_lens.db.scoring import WeightedSignal
from esg_lens.scoring.aggregate import pillar_score
from esg_lens.scoring.composite import composite_score
from scripts.coverage_report import STAGES, secondary, summarize
from scripts.coverage_study import ORIGINAL, SAMPLE, companies

REPORT = Path("docs/validation/coverage-2026-12-24")


def test_coverage_snapshot():
    cfg = get_scoring_config()
    sample = companies()
    summary = json.loads((REPORT / "summary.json").read_text())
    assert hashlib.sha256(SAMPLE.read_bytes()).hexdigest() == summary["sample_sha256"]
    assert summary["config_hash"] == cfg.config_hash
    _, feeds = secondary(REPORT / "secondary.jsonl", sample, cfg.config_hash)
    records = list(map(json.loads, (REPORT / "companies.jsonl").read_text().splitlines()))
    assert summary["coverage"] == summarize(records)
    old = json.loads(ORIGINAL.read_text())["companies"]
    ledger = defaultdict(list)
    seen = set()
    with (REPORT / "google_rss.csv").open() as stream:
        for row in csv.DictReader(stream):
            key = (row["ticker"], row["content_hash"])
            assert key not in seen and row["ticker"] in feeds
            seen.add(key)
            ledger[row["ticker"], row["first_stage"]].append(row)
    for issuer, record in zip(sample, records, strict=True):
        ticker = issuer["ticker"]
        assert ticker == record["ticker"]
        assert issuer["sector"] == record["sector"]
        assert record["cik"] == feeds[ticker]["cik"]
        assert record["historical_gap"] == (ticker in old and old[ticker]["score"] is None)
        for source in ("gdelt_bulk", "sec_litigation"):
            assert record[source] == feeds[ticker][source]["score"]
        stages = record["stages"]
        assert list(stages) == STAGES[:len(stages)]
        if record["historical_gap"]:
            assert "history" in stages
        if record["final"] is None:
            assert list(stages) == STAGES
        assert record["baseline"] == stages["baseline"]["score"]
        assert record["final"] == list(stages.values())[-1]["score"]
        groups = {p: [] for p in "ESG"}
        for name, stage in stages.items():
            for row in ledger.pop((ticker, name), []):
                assert stage["start"] <= row["published_at"] <= summary["rss_end"]
                groups[row["pillar"]].append(WeightedSignal(
                    float(row["weight_source"]), float(row["weight_recency"]),
                    float(row["sentiment"]), int(row["severity"]),
                    float(row["weight_evidence"]), float(row["weight"]),
                ))
            assert sum(map(len, groups.values())) == stage["signals"]
            pillars = {p: pillar_score(group, cfg) for p, group in groups.items()}
            for pillar, value in pillars.items():
                assert stage["pillars"][pillar] == pytest.approx(value)
            assert stage["score"] == pytest.approx(composite_score(pillars, issuer["sector"], cfg))
    assert not ledger
