from copy import deepcopy

import pytest

from scripts.review_headlines import metrics, reconcile, sample


def test_review_inventory():
    rows = sample()
    for field in ["id", "url", "text"]:
        assert len({r[field] for r in rows}) == 300
    assert all(set(r) == {"id", "url", "text"} for r in rows)


def test_disputes_and_grouping():
    rows = sample()[:2]
    a = {"reviewer": "A", "labels": {
        r["id"]: {"topic": "E", "tone": "neutral", "group": "same event"} for r in rows}}
    with pytest.raises(ValueError):
        reconcile(rows, a, a, {})
    b = deepcopy(a)
    b["reviewer"] = "B"
    key = rows[0]["id"]
    b["labels"][key]["topic"] = "M"
    with pytest.raises(ValueError, match="Adjudicate"):
        reconcile(rows, a, b, {})
    result = reconcile(rows, a, b, {key: dict(b["labels"][key], reason="two pillars")})
    assert result[key]["topic"] == "M"
    assert len({r["held"] for r in result.values()}) == 1


def test_confusion():
    score = metrics(["E", "S"], ["E", "E"], ["E", "S"])
    assert score["accuracy"] == 0.5
    assert score["macro_f1"] == pytest.approx(1/3)
    assert score["confusion"]["S"]["E"] == 1
