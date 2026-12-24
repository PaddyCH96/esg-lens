"""Export dated, text-free evidence and coverage tables. Inputs stay local."""
import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from esg_lens.config import get_scoring_config
from esg_lens.db.engine import get_connection
from scripts.coverage_study import ORIGINAL, ROOT, SAMPLE, TOPICS, companies

STAGES = ["baseline", *TOPICS]
SOURCES = ("gdelt_bulk", "sec_litigation")


def secondary(path, sample, config):
    header, *records = map(json.loads, path.read_text().splitlines())
    rows = {r["ticker"]: r for r in records}
    if (header["config"] != config or len(records) != len(sample)
            or set(rows) != {c["ticker"] for c in sample}):
        raise ValueError("Secondary sample or configuration mismatch")
    if len({r["cik"] for r in records if r["cik"]}) != len(records):
        raise ValueError("Missing or duplicate CIK")
    for row in records:
        for source in SOURCES:
            if "score" not in row[source]:
                raise ValueError(f"Unresolved source failure for {row['ticker']} {source}")
    return header, rows


def coverage(values):
    scored = sum(v is not None for v in values)
    return {"scored": scored, "missing": len(values) - scored, "total": len(values)}


def summarize(records):
    sectors = defaultdict(list)
    for r in records:
        sectors[r["sector"]].append(r)
    result = {}
    for sector, group in [("All", records), *sorted(sectors.items())]:
        result[sector] = {
            key: coverage([r[key] for r in group])
            for key in ("baseline", "final", *SOURCES)
        }
    return result


def snapshots(conn, ticker, config, end, historical_gap):
    rows = conn.execute(
        "SELECT s.*,p.payload FROM esg_scores s JOIN score_snapshots p ON p.score_id=s.id "
        "WHERE ticker=? ORDER BY s.id", (ticker,)
    ).fetchall()
    if not rows or len(rows) > len(STAGES):
        raise ValueError(f"Invalid number of stages for {ticker}")
    if ((rows[-1]["composite_score"] is None and len(rows) != len(STAGES))
            or (historical_gap and len(rows) < 2)):
        raise ValueError(f"Incomplete expansion for {ticker}")
    evidence = []
    seen = set()
    stages = {}
    for stage, row in zip(STAGES, rows):
        if row["config_hash"] != config or row["window_end"] != end or row["status"] == "failed":
            raise ValueError(f"Incompatible snapshot for {ticker}")
        payload = json.loads(row["payload"])
        stages[stage] = {
            "score": row["composite_score"], "confidence": row["confidence"],
            "documents": row["n_documents"], "signals": row["n_signals"],
            "evidence": row["evidence_weight"], "start": row["window_start"],
            "pillars": {k: v["score"] for k, v in payload["pillars"].items()},
        }
        for signal in payload["signals"]:
            if signal["signal_id"] in seen:
                continue
            seen.add(signal["signal_id"])
            digest = conn.execute(
                "SELECT d.content_hash FROM raw_documents d JOIN esg_signals s ON s.document_id=d.id "
                "WHERE s.id=?", (signal["signal_id"],)
            ).fetchone()[0]
            evidence.append([ticker, stage, digest, *[signal[k] for k in (
                "published_at", "source_tier", "pillar", "category", "weight_evidence",
                "weight", "weight_source", "weight_recency", "sentiment", "controversy_severity"
            )]])
    if len(seen) != rows[-1]["n_signals"]:
        raise ValueError(f"Non-cumulative evidence for {ticker}")
    return stages, evidence


def export(conn, end, output):
    sample = companies()
    config = get_scoring_config().config_hash
    original = json.loads(ORIGINAL.read_text())["companies"]
    header, feeds = secondary(output / "secondary.jsonl", sample, config)
    records, evidence = [], []
    for company in sample:
        ticker = company["ticker"]
        gap = ticker in original and original[ticker]["score"] is None
        stages, signals = snapshots(conn, ticker, config, end, gap)
        evidence.extend(signals)
        last = list(stages.values())[-1]
        exclusions = dict(conn.execute(
            "SELECT exclusion_reason,count(*) FROM esg_signals WHERE ticker=? AND included=0 "
            "GROUP BY exclusion_reason", (ticker,)
        ).fetchall())
        if sum(exclusions.values()) + last["signals"] != last["documents"]:
            raise ValueError(f"Signal count mismatch for {ticker}")
        records.append({
            "ticker": ticker, "sector": company["sector"], "cik": feeds[ticker]["cik"],
            "historical_gap": gap, "baseline": stages["baseline"]["score"], "final": last["score"],
            **{source: feeds[ticker][source]["score"] for source in SOURCES},
            "exclusions": exclusions, "stages": stages,
        })
    summary = {
        "rss_end": end, "secondary_end": header["end"], "config_hash": config,
        "sample_sha256": hashlib.sha256(SAMPLE.read_bytes()).hexdigest(),
        "coverage": summarize(records),
        "collection_attempts": dict(Counter(row[0] for row in conn.execute("SELECT status FROM collection_runs"))),
    }
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    (output / "companies.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records))
    with (output / "google_rss.csv").open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["ticker", "first_stage", "content_hash", "published_at", "source_tier",
                         "pillar", "category", "weight_evidence", "weight", "weight_source", "weight_recency", "sentiment", "severity"])
        writer.writerows(evidence)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Directory containing secondary.jsonl")
    parser.add_argument("--directory", type=Path, default=ROOT)
    args = parser.parse_args()
    with closing(get_connection(args.directory / "study.db")) as database:
        export(database, (args.directory / "end").read_text(), args.output)
