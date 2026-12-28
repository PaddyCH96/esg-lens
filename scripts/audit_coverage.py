"""Replay the frozen 150-issuer ledger without changing production weights."""
import csv
import json
from collections import defaultdict
from types import SimpleNamespace
from pathlib import Path
from statistics import median

from esg_lens.config import get_scoring_config
from esg_lens.db.scoring import WeightedSignal
from esg_lens.scoring.aggregate import pillar_score
from esg_lens.scoring.composite import composite_score
from scripts.sensitivity import spearman

ROOT = Path("docs/validation/coverage-2026-12-24")


def audit():
    cfg = get_scoring_config()
    if cfg.config_hash != json.loads((ROOT / "summary.json").read_text())["config_hash"]:
        raise ValueError("Scoring configuration changed")
    records = [json.loads(x) for x in (ROOT / "companies.jsonl").read_text().splitlines()]
    ledger = defaultdict(list)
    with (ROOT / "google_rss.csv").open() as stream:
        for row in csv.DictReader(stream):
            ledger[row["ticker"]].append(row)

    def replay(case):
        params = SimpleNamespace(**cfg.raw)
        if case == "half penalty":
            params.k = {i: k / 2 for i, k in cfg.k.items()}
        result = {}
        for record in records:
            ticker = record["ticker"]
            groups = {p: [] for p in "ESG"}
            for row in ledger[ticker]:
                src, rec, ev, weight, sentiment = (float(row[k]) for k in (
                    "weight_source", "weight_recency", "weight_evidence", "weight", "sentiment"))
                p = row["pillar"]
                factor = 1.
                if case == "45 day decay":
                    factor = rec
                    rec *= rec
                elif case == "equal sources":
                    factor = 1 / src
                    src = 1.
                elif case == "equal categories":
                    weight = ev / list(cfg.category_to_pillar.values()).count(p)
                groups[p].append(WeightedSignal(src, rec, sentiment, int(row["severity"]),
                                                ev * factor, weight * factor))
            scores = {p: pillar_score(group, params) for p, group in groups.items()}
            sector = None if case == "default pillars" else record["sector"]
            result[ticker] = composite_score(scores, sector, params)
        return result

    base = replay("original")
    for record in records:
        value = base[record["ticker"]]
        expected = record["final"]
        if value != expected and (None in (value, expected) or abs(value - expected) > 1e-8):
            raise ValueError(record["ticker"])
    print("Replayed", len(base), "companies")
    for case in ["default pillars", "equal categories", "45 day decay", "equal sources",
                 "half penalty"]:
        alt = replay(case)
        common = [t for t in base if None not in (base[t], alt[t])]
        delta = {t: abs(base[t] - alt[t]) for t in common}
        largest = max(delta, key=delta.get)
        print(case, len(common), sum(x is not None for x in alt.values()),
              round(median(delta.values()), 3), largest, round(delta[largest], 3), sum(d >= 5 for d in delta.values()),
              round(spearman([base[t] for t in common], [alt[t] for t in common]), 4))
    scored = [t for t in base if base[t] is not None]
    print("Signal count vs score", spearman([len(ledger[t]) for t in scored],
                                           [base[t] for t in scored]))


if __name__ == "__main__":
    audit()
