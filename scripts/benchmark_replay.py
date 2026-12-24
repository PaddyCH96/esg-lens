"""Recreate Phase 4 results from frozen public evidence, without live requests."""

import argparse
import csv
import json
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

from esg_lens.config import get_scoring_config
from esg_lens.db.engine import get_connection
from esg_lens.db.scoring import WeightedSignal
from esg_lens.scoring.aggregate import pillar_score
from esg_lens.scoring.composite import composite_score
from scripts.benchmark import evaluate, load_ratings
from scripts.benchmark_charts import render
from scripts.benchmark_extension import ROOT, extension
from scripts.benchmark_stats import summary
from scripts.coverage_report import snapshots

ORIGINAL = Path("docs/validation/coverage-2026-12-24")
STUDY = Path("docs/validation/benchmark-2026-12-24")


def export_extension():
    end = (ROOT / "end").read_text()
    config = get_scoring_config().config_hash
    evidence, records = [], []
    with closing(get_connection(ROOT / "study.db")) as conn:
        for issuer in extension():
            ticker = issuer["ticker"]
            stages, signals = snapshots(conn, ticker, config, end, False)
            evidence.extend(signals)
            records.append(
                {
                    "ticker": ticker,
                    "sector": issuer["sector"],
                    "cik": issuer["cik"],
                    "config_hash": config,
                    "end": end,
                    "stages": stages,
                    "final": list(stages.values())[-1]["score"],
                }
            )
    (STUDY / "extension.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records))
    with (STUDY / "google_rss.csv").open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow((ORIGINAL / "google_rss.csv").read_text().splitlines()[0].split(","))
        writer.writerows(evidence)


def frozen_scores(cfg):
    header = json.loads((ORIGINAL / "summary.json").read_text())
    if cfg.config_hash != header["config_hash"]:
        raise ValueError("Use the archived Phase 3 scoring configuration")
    scores = {}
    for directory, filename, cohort in (
        (ORIGINAL, "companies.jsonl", "original"),
        (STUDY, "extension.jsonl", "extension"),
    ):
        records = list(map(json.loads, (directory / filename).read_text().splitlines()))
        groups = {r["ticker"]: {p: [] for p in "ESG"} for r in records}
        with (directory / "google_rss.csv").open() as f:
            for row in csv.DictReader(f):
                groups[row["ticker"]][row["pillar"]].append(
                    WeightedSignal(
                        float(row["weight_source"]),
                        float(row["weight_recency"]),
                        float(row["sentiment"]),
                        int(row["severity"]),
                        float(row["weight_evidence"]),
                        float(row["weight"]),
                    )
                )
        for r in records:
            ticker = r["ticker"]
            if ticker in scores or r.get("config_hash", cfg.config_hash) != cfg.config_hash:
                raise ValueError(f"Invalid score snapshot for {ticker}")
            stage = list(r["stages"].values())[-1]
            pillars = {p: pillar_score(group, cfg) for p, group in groups[ticker].items()}
            value = composite_score(pillars, r["sector"], cfg)
            if pillars != stage["pillars"] or value != r["final"]:
                raise ValueError(f"Evidence does not reproduce {ticker}")
            end = r.get("end", header["rss_end"])
            scores[ticker] = {
                "sector": r["sector"],
                "cik": r["cik"],
                "cohort": cohort,
                "confidence": stage["confidence"],
                "window_end": end,
                "computed_at": end,
                "pillars": pillars,
                "composite_score": value,
                "status": "ok" if value is not None else "insufficient_data",
            }
    return scores


def sensitivity(pairs, scores, cfg):
    results = {}
    for pillar in "ESG":
        for factor in (0.75, 1.25):
            trial = []
            for pair in pairs:
                score = scores[pair["ticker"]]
                weights = cfg.pillar_weights
                base = weights["overrides"].get(score["sector"], weights["default"])
                adjusted = {**base, pillar: base[pillar] * factor}
                variant = SimpleNamespace(pillar_weights={"overrides": {}, "default": adjusted})
                value = composite_score(score["pillars"], score["sector"], variant)
                trial.append({**pair, "composite": value})
            results[f"{pillar} x {factor}"] = summary(trial)
    return results


def replay():
    cfg = get_scoring_config()
    scores = frozen_scores(cfg)
    ratings = load_ratings(STUDY / "ratings.csv")
    if any(
        not r.get("issuer")
        or not r.get("cik")
        or not 0 <= r["score"] <= 100
        or r["provider"] != "WBA Nature Benchmark 2026"
        or not r["higher_is_better"]
        or r["as_of"] != "2026-01-13"
        for r in ratings
    ):
        raise ValueError("Unexpected WBA release or scale")
    result = evaluate(scores, ratings, cfg.config_hash, continuous=True)
    result["statistics"]["pillar_sensitivity"] = sensitivity(result["pairs"], scores, cfg)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--export-extension", action="store_true", help="Refresh from local study DB"
    )
    parser.add_argument("--output", type=Path, default=Path("data/benchmark"))
    args = parser.parse_args()
    if args.export_extension:
        export_extension()
    report = replay()
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "results.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    if report["paired_count"] > 1:
        render(report, args.output / "charts.svg")
    print(report["paired_count"], report["spearman_higher_is_better"])
    raise SystemExit(0 if report["complete"] else 1)
