"""Read-only application queries, separate from HTTP route orchestration."""
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from fastapi import HTTPException
from esg_lens.config import PROJECT_ROOT, get_scoring_config, settings
from esg_lens.nlp.pipeline import signal_version
import re

PREFIX = "/api/v1"

def normalize_ticker(value):
    value = value.strip().upper()
    if not re.fullmatch(r"[A-Z0-9.\-]{1,10}", value):
        raise ValueError(f"Invalid ticker: {value}")
    return value

def score_row(conn, ticker, as_of=None):
    try:
        ticker = normalize_ticker(ticker)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    row = conn.execute(
        "SELECT s.*, snap.payload FROM esg_scores s LEFT JOIN score_snapshots snap ON snap.score_id=s.id "
        "WHERE s.ticker=? AND (? IS NULL OR date(s.computed_at)<=?) "
        "ORDER BY julianday(s.computed_at) DESC,s.id DESC LIMIT 1",
        (ticker, as_of, as_of),
    ).fetchone()
    if row is None:
        raise HTTPException(404, f"No score for {ticker}. Submit a portfolio analysis first.")
    return row


def job_status(job_id: str, conn):
    job = conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not job:
        raise HTTPException(404, "Unknown job.")
    items = [dict(row) for row in conn.execute(
        "SELECT i.ticker,i.status,i.n_documents,s.composite_score AS score,i.error "
        "FROM job_items i LEFT JOIN esg_scores s ON s.id=i.score_id AND s.status='ok' WHERE i.job_id=? ORDER BY i.id",
        (job_id,),
    )]
    done, failed, total = job["n_completed"], job["n_failed"], job["n_total"]
    payload = {"job_id": job_id, "status": job["status"], "items": items, "error": job["error"],
               "created_at": job["created_at"], "started_at": job["started_at"],
               "finished_at": job["finished_at"],
               "progress": {"completed": done, "failed": failed, "total": total,
                            "percent": round((done + failed) * 100 / total, 1),
                            "current_ticker": job["current_ticker"], "current_stage": job["current_stage"]}}
    if job["finished_at"]:
        scores = [item["score"] for item in items if item["score"] is not None]
        payload["summary"] = {"portfolio_score": sum(scores) / len(scores) if scores else None,
                              "weighting": "equal", "scored": len(scores), "unscored": total - len(scores)}
        payload["links"] = {"scores": [f"{PREFIX}/company/{item['ticker']}/score" for item in items
                                       if item["status"] == "done"]}
    return payload


def company_score(ticker: str, conn, include_evidence: bool = True,
                  evidence_limit: int = 5, as_of: date | None = None):
    row = score_row(conn, ticker, as_of.isoformat() if as_of else None)
    company = conn.execute("SELECT * FROM companies WHERE ticker=?", (row["ticker"],)).fetchone()
    snapshot = json.loads(row["payload"] or "{}")
    pillars = snapshot.get("pillars") or {
        p: {"score": row[f"{p.lower()}_score"], "penalty": row[f"{p.lower()}_penalty"],
            "n_signals": None, "status": "ok" if row[f"{p.lower()}_score"] is not None else "insufficient_data"}
        for p in "ESG"
    }
    evidence = {"n_documents_collected": row["n_documents"], "n_documents_esg_relevant": row["n_signals"],
                "window": {"start": row["window_start"], "end": row["window_end"]},
                "sources": snapshot.get("sources", {}), "source_coverage": snapshot.get("source_coverage", {})}
    if include_evidence:
        evidence["top_contributors"] = snapshot.get("top_contributors", [])[:evidence_limit]
    computed = datetime.fromisoformat(row["computed_at"])
    if computed.tzinfo is None:
        computed = computed.replace(tzinfo=timezone.utc)
    return {"ticker": row["ticker"],
            "company": {k: company[k] for k in ("name", "sector", "industry", "country", "market_cap")},
            "score": {"composite": row["composite_score"], "status": row["status"], "confidence": row["confidence"],
                      "sector_percentile": row["sector_percentile"], "pillars": pillars,
                      "pillar_weights": snapshot.get("pillar_weights"),
                      "pillar_weights_note": "Weights are renormalised over pillars with sufficient evidence."},
            "evidence": evidence,
            "benchmark": {"external_esg_score": company["external_esg_score"],
                          "external_esg_provider": company["external_esg_provider"],
                          "note": "External scores are for comparison only."},
            "methodology": {"version": row["methodology_version"], "config_hash": row["config_hash"],
                            "docs_url": f"{PREFIX}/methodology"},
            "computed_at": row["computed_at"],
            "is_stale": (datetime.now(timezone.utc) - computed > timedelta(days=settings.RETENTION_DAYS)
                         or row["config_hash"] != get_scoring_config().config_hash)}


def company_history(ticker: str, conn, limit: int = 30):
    latest = score_row(conn, ticker)
    rows = conn.execute(
        "SELECT computed_at,composite_score,e_score,s_score,g_score,confidence,status,methodology_version,config_hash "
        "FROM esg_scores WHERE ticker=? ORDER BY julianday(computed_at) DESC,id DESC LIMIT ?",
        (latest["ticker"], limit),
    )
    return {"ticker": latest["ticker"], "items": [dict(row) for row in rows]}


def company_documents(ticker: str, conn, pillar: str | None = None,
                      included: bool | None = None, limit: int = 50,
                      offset: int = 0):
    latest = score_row(conn, ticker)
    snapshot = json.loads(latest["payload"] or "{}")
    version = snapshot.get("model_version") or signal_version(get_scoring_config())
    rows = conn.execute(
        """SELECT d.id,d.title,d.url,d.source,d.domain,d.published_at,
                  s.id AS signal_id,s.pillar,s.category,s.included,s.exclusion_reason
           FROM raw_documents d LEFT JOIN esg_signals s ON s.document_id=d.id AND s.model_version=?
           WHERE d.ticker=? AND (? IS NULL OR s.pillar=?) AND (? IS NULL OR s.included=?)
           ORDER BY julianday(d.published_at) DESC,d.id DESC LIMIT ? OFFSET ?""",
        (version, latest["ticker"], pillar, pillar, included, included, limit, offset),
    )
    return {"ticker": latest["ticker"], "limit": limit, "offset": offset, "items": [dict(row) for row in rows]}


def source_health(conn):
    rows = conn.execute("SELECT source,ticker,status,n_fetched,error,ran_at FROM collection_runs "
                        "WHERE id IN (SELECT max(id) FROM collection_runs GROUP BY source,ticker)")
    return {"scope": "Latest collection attempt per source and company; not an uptime guarantee",
            "items": [dict(row) for row in rows]}


def methodology():
    cfg = get_scoring_config()
    return {"version": cfg.version, "config_hash": cfg.config_hash, "weights": cfg.raw,
            "docs_url": f"{PREFIX}/methodology/notes"}


def methodology_notes():
    return Path(PROJECT_ROOT, "docs", "scoring_methodology.md").read_text(encoding="utf-8")
