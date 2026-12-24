import json
from xml.etree import ElementTree

import pytest

from scripts.benchmark import benchmark, evaluate, load_ratings
from scripts.benchmark_charts import render
from scripts.benchmark_replay import STUDY, replay
from scripts.benchmark_stats import bootstrap, tau_b


def rating(ticker, score=1, day="2026-01-13"):
    return {
        "ticker": ticker,
        "provider": "fixture",
        "score": score,
        "as_of": day,
        "higher_is_better": True,
        "source_url": "https://example.org",
    }


def score(value):
    return {
        "composite_score": value,
        "confidence": 0.75,
        "sector": "A & B",
        "status": "ok",
        "window_end": "2026-12-24",
        "computed_at": "2026-12-24",
    }


def test_temporal_boundaries_and_missing():
    scores = {key: score(i) for i, key in enumerate("ABCDE")}
    rows = [
        rating("A", day="2025-12-24"),
        rating("B", day="2025-12-23"),
        rating("C", day="2026-12-25"),
        dict(rating("D"), cik="0000000001"),
        rating("F"),
    ]
    result = evaluate(scores, rows, "test")
    assert result["paired_count"] == 1
    assert result["pairs"][0]["age_days"] == 365
    assert result["exclusions"] == {
        "B": "stale rating",
        "C": "future rating",
        "D": "CIK mismatch",
        "E": "no external rating",
        "F": "no issuer for selected configuration",
    }


def test_multiple_configs_and_no_fallback(db_conn):
    db_conn.execute(
        "INSERT INTO companies(ticker,name,fetched_at) VALUES('A','Alpha','2026-12-24')"
    )
    for config, value in [("one", 50), ("two", 10), ("two", None)]:
        db_conn.execute(
            """INSERT INTO esg_scores
            (ticker,composite_score,status,confidence,methodology_version,config_hash,window_start,window_end)
            VALUES('A',?,?,.5,'v1',?,'2026-09-01','2026-12-24')""",
            (value, "ok" if value is not None else "insufficient_data", config),
        )
    with pytest.raises(ValueError, match="configuration"):
        benchmark(db_conn, [rating("A")])
    assert benchmark(db_conn, [rating("A")], "one")["pairs"][0]["composite"] == 50
    assert benchmark(db_conn, [rating("A")], "two")["paired_count"] == 0


def test_reject_duplicate_issuer():
    rows = [dict(rating(t), cik="0000000001") for t in "AB"]
    with pytest.raises(ValueError, match="CIK"):
        evaluate({}, rows, "test")


def test_constant_comparison_never_passes():
    scores = {str(i): score(i) for i in range(50)}
    result = evaluate(scores, [rating(k) for k in scores], "test")
    assert not result["complete"]
    assert result["statistics"]["spearman"] is None
    assert result["statistics"]["kendall_tau_b"] is None
    assert result["statistics"]["pearson"] is None


def test_ties_bootstrap_and_chart_escaping(tmp_path):
    x, y = [1, 1, 2], [3, 2, 2]
    assert tau_b(x, y) == pytest.approx(-0.5)
    assert bootstrap(x, y, True, 100) == bootstrap(x, y, True, 100)
    result = evaluate({"A": score(1), "B": score(2)}, [rating("A"), rating("B", 2)], "test")
    assert result["statistics"]["pearson"] is None
    path = tmp_path / "chart.svg"
    render(result, path)
    assert ElementTree.parse(path).getroot().tag.endswith("svg")


def test_published_results_replay():
    ratings = load_ratings(STUDY / "ratings.csv")
    assert len(ratings) == len({r["issuer"] for r in ratings}) == 75
    result = replay()
    assert result["complete"]
    assert result["statistics"]["original"]["n"] == 33
    expected = json.loads((STUDY / "results.json").read_text())
    assert expected["pairs"] == result["pairs"]
    assert expected["exclusions"] == result["exclusions"]
    for key in ("spearman", "kendall_tau_b", "pearson"):
        assert expected["statistics"][key] == pytest.approx(result["statistics"][key])
        assert expected["statistics"]["bootstrap"][key]["interval95"] == pytest.approx(
            result["statistics"]["bootstrap"][key]["interval95"]
        )
