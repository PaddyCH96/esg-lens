"""GDELT DOC 2.1 collector per CONTEXT.md D-01..D-03.

- D-01: Broad ESG bundle = scoring.yaml category_weights keys + controversy_lexicon.yaml tiers 1-3 triggers
- D-02: Filter short/ambiguous aliases (len <=4 or stoplist), quote multi-word aliases
- D-03: Quote multi-word terms, chunk at 400 raw chars into 2 sequential queries with warning
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx
import structlog
import yaml

from esg_lens.collectors.base import Collector, RawDocument, content_hash
from esg_lens.collectors.http import get_http_client
from esg_lens.config import CONFIG_DIR, load_yaml

log = structlog.get_logger(__name__)

GDELT_DOC_URL = "https://api.gdeltproject.org/api/v2/doc/doc"

# Stoplist per D-02 — short entity suffixes and generic corp terms
STOPLIST = {"inc", "corp", "ltd", "plc", "llc", "co", "group", "holdings", "inc.", "corp.", "ltd.", "holdings,"}

_esg_terms_cache: list[str] | None = None


def filtered_aliases(aliases: list[str]) -> list[str]:
    """Filter aliases per D-02: drop len <=4 or stoplist, quote multi-word.

    All raw aliases remain in company_aliases table — filtering applies only to query construction.
    """
    out: list[str] = []
    for a in aliases:
        stripped = a.strip()
        # D-02 filtering len <=4
        if len(stripped) <= 4:
            continue
        lower = stripped.lower()
        # stoplist check — normalize trailing punctuation
        cleaned = lower.rstrip(".,")
        if lower in STOPLIST or cleaned in STOPLIST:
            continue
        # also check bare word without punctuation
        if cleaned in STOPLIST:
            continue
        if " " in stripped:
            out.append(f'"{stripped}"')
        else:
            out.append(stripped)
    return out


def _load_esg_terms() -> list[str]:
    """Load ESG bundle per D-01: union of scoring.yaml category_weights keys + lexicon tiers 1-3."""
    global _esg_terms_cache
    if _esg_terms_cache is not None:
        return _esg_terms_cache
    terms: set[str] = set()
    # scoring.yaml category_weights
    try:
        scoring_path = CONFIG_DIR / "scoring.yaml"
        if scoring_path.exists():
            raw = yaml.safe_load(scoring_path.read_text()) or {}
            for cat in raw.get("category_weights", {}).keys():
                terms.add(cat)
    except Exception as e:
        log.warning("gdelt_scoring_load_failed", error=str(e))
    # controversy_lexicon.yaml tiers 1,2,3
    try:
        lex_path = CONFIG_DIR / "controversy_lexicon.yaml"
        if lex_path.exists():
            raw = yaml.safe_load(lex_path.read_text()) or {}
            tiers = raw.get("tiers", {})
            for tier_key in (1, 2, 3, "1", "2", "3"):
                tier = tiers.get(tier_key)
                if tier and isinstance(tier, dict):
                    for t in tier.get("triggers", []):
                        terms.add(str(t))
    except Exception as e:
        log.warning("gdelt_lexicon_load_failed", error=str(e))
    if not terms:
        terms = {"Climate Change", "oil spill", "bribery", "fraud", "fine"}
    _esg_terms_cache = sorted(terms)
    return _esg_terms_cache


def primary_alias(aliases: list[str], ticker: str) -> str:
    """Pick ONE alias for the search query.

    Phase 1 OR-ed every alias into the query, which inflated it and bought nothing: GDELT matches
    article text, and "Apple Inc" already retrieves the articles "Apple" would. Disambiguation is
    the Phase 2 entity gate's job (spaCy NER against the full alias table), not the search query's.
    Prefer the longest alias, which is the most specific and least ambiguous.
    """
    usable = [a.strip() for a in filtered_aliases(aliases) if a and a.strip()]
    if not usable:
        return ticker.upper()
    return max(usable, key=len).strip('"')


def build_theme_queries(
    aliases: list[str],
    ticker: str,
    themes_config: dict | None = None,
) -> list[tuple[str, str]]:
    """Build one short, theme-based GDELT query per pillar. Returns [(pillar, query), ...].

    Replaces the D-01/D-02/D-03 term bundle, which produced a 913-character query that GDELT
    refused outright with "Your query was too short or too long." Themes are GDELT's own
    classifications over full article text, so they are both shorter to express and more precise
    than matching bare words — the old bundle matched the literal word "fine".

    Themes are consumed in the priority order given in config/gdelt_themes.yaml and truncated to
    fit max_query_chars, so the most valuable themes survive.
    """
    if themes_config is None:
        themes_config = load_yaml("gdelt_themes")
    max_chars = int(themes_config.get("max_query_chars", 240))
    max_themes = int(themes_config.get("max_themes_per_query", 6))

    alias = primary_alias(aliases, ticker)
    alias_group = f'("{alias}")'

    queries: list[tuple[str, str]] = []
    for pillar, themes in (themes_config.get("pillars") or {}).items():
        chosen: list[str] = []
        for theme in list(themes)[:max_themes]:
            candidate = chosen + [f"theme:{theme}"]
            q = f'{alias_group} ({" OR ".join(candidate)})'
            if len(q) > max_chars:
                break
            chosen = candidate
        if not chosen:
            log.warning("gdelt_no_theme_fits", ticker=ticker, pillar=pillar, alias=alias)
            continue
        query = f'{alias_group} ({" OR ".join(chosen)})'
        if len(query) > max_chars:  # pragma: no cover - defensive
            log.warning("gdelt_query_over_budget", ticker=ticker, pillar=pillar, chars=len(query))
            continue
        queries.append((pillar, query))
    return queries


def build_gdelt_queries(
    aliases: list[str],
    esg_terms: list[str] | None = None,
    max_chars: int = 400,
) -> list[str]:
    """Build GDELT queries per D-03: alias OR-group plus ESG bundle, quoted, chunked at 400 raw chars."""
    if esg_terms is None:
        esg_terms = _load_esg_terms()
    # filtered alias OR-group per D-02
    alias_group = " OR ".join(filtered_aliases(aliases))
    # bundle with quoted multi-word terms per D-03
    bundle_terms = [f'"{t}"' if " " in t else t for t in esg_terms]
    bundle = " OR ".join(bundle_terms)
    if alias_group:
        full = f"({alias_group}) ({bundle})"
    else:
        # fallback if all aliases filtered — use bundle only (ticker fallback handled by caller)
        full = f"({bundle})"
    # D-03 400 char chunk — check raw char length before URL-encoding
    if len(full) <= max_chars:
        return [full]
    # chunk bundle in half into 2 sequential queries
    mid = len(esg_terms) // 2
    first_terms = esg_terms[:mid]
    second_terms = esg_terms[mid:]
    first_q = " OR ".join(f'"{t}"' if " " in t else t for t in first_terms)
    second_q = " OR ".join(f'"{t}"' if " " in t else t for t in second_terms)
    if alias_group:
        q1 = f"({alias_group}) ({first_q})"
        q2 = f"({alias_group}) ({second_q})"
    else:
        q1 = f"({first_q})"
        q2 = f"({second_q})"
    # log structlog warning gdelt_query_chunked with raw length and encoded length and query count
    try:
        encoded_len = len(full.encode("utf-8"))
    except Exception:
        encoded_len = len(full)
    log.warning(
        "gdelt_query_chunked",
        raw_length=len(full),
        chars=len(full),
        encoded_len=encoded_len,
        encoded_length=encoded_len,
        queries=2,
        query_count=2,
    )
    return [q1, q2]


def normalize_domain(url: str | None) -> str | None:
    """Normalize domain to lowercase without www. via urlparse hostname."""
    if not url:
        return None
    try:
        host = urlparse(url).hostname or ""
        host = host.lower()
        if host.startswith("www."):
            host = host[4:]
        return host or None
    except Exception:
        return None


def parse_seendate(s: str | None) -> str | None:
    """Parse GDELT seendate to ISO-8601 UTC.

    GDELT returns seendate as '20260903T091200Z' (%Y%m%dT%H%M%SZ) or ISO variants.
    """
    if not s:
        return None
    # Primary format per spec: %Y%m%dT%H%M%SZ
    for fmt in ("%Y%m%dT%H%M%SZ", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S", "%Y%m%dT%H%M%S"):
        try:
            dt = datetime.strptime(s, fmt)
            # treat as UTC
            dt = dt.replace(tzinfo=timezone.utc)
            return dt.isoformat().replace("+00:00", "Z")
        except ValueError:
            continue
    # fallback: try fromisoformat
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    except Exception:
        return s


class GdeltCollector(Collector):
    """GDELT DOC 2.1 collector implementing D-01..D-03."""

    source = "gdelt"

    def _resolve_aliases(self, ticker: str) -> list[str]:
        """Resolve aliases from company_aliases table if available, else ticker."""
        if self.conn is None:
            return [ticker]
        rows = self.conn.execute(
            "SELECT alias FROM company_aliases WHERE ticker=? UNION "
            "SELECT name FROM companies WHERE ticker=? AND name<>ticker",
            (ticker.upper(), ticker.upper()),
        )
        return [row[0] for row in rows if row[0]] or [ticker]

    async def fetch(
        self,
        ticker: str,
        since: str | None = None,
        *,
        job_id: str | None = None,
        force_refresh: bool = False,
        aliases: list[str] | None = None,
    ) -> list[RawDocument]:
        ticker = ticker.upper()
        # A connection timeout affects the endpoint, not just one ticker.
        if job_id and self.conn is not None and self.conn.execute(
            "SELECT 1 FROM collection_runs WHERE job_id=? AND source='gdelt' "
            "AND status='failed' AND error LIKE 'ConnectTimeout%' LIMIT 1", (job_id,)
        ).fetchone():
            raise RuntimeError("DOC unavailable after a connection timeout in this portfolio")
        # Resolve aliases: caller-provided aliases take precedence, else DB lookup
        if aliases is None:
            aliases = self._resolve_aliases(ticker)
            # Ensure ticker is considered if not already in aliases after filtering? keep as is
            if not aliases:
                aliases = [ticker]
        # Theme-based queries (01b-02). The D-01/D-02/D-03 term bundle produced a
        # 913-character query GDELT refused outright; these run 160-230 characters.
        theme_queries = build_theme_queries(aliases, ticker)

        seen_hashes: set[str] = set()
        docs: list[RawDocument] = []
        rejected = 0
        client = get_http_client()

        for pillar, query in theme_queries:
            params: dict[str, str | int] = {
                "query": query,
                "mode": "artlist",
                "format": "json",
                "maxrecords": 250,
                "timespan": "3months",
            }
            # If since provided, use startdatetime/enddatetime instead of timespan
            if since:
                try:
                    # since expected as YYYY-MM-DD or ISO
                    dt_since = datetime.fromisoformat(since.replace("Z", "+00:00"))
                    if dt_since.tzinfo is None:
                        dt_since = dt_since.replace(tzinfo=timezone.utc)
                    start = dt_since.strftime("%Y%m%d%H%M%S")
                    end = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
                    params["startdatetime"] = start
                    params["enddatetime"] = end
                    params.pop("timespan", None)
                except Exception:
                    pass

            # Sequential GET to GDELT DOC 2.1 mode=artlist&format=json with maxrecords 250
            try:
                resp = await client.get(
                    GDELT_DOC_URL, params=params, force_refresh=force_refresh,
                )
            except httpx.HTTPError as exc:
                # A later request can exhaust retries after earlier pillars succeeded.
                if not docs:
                    raise
                rejected += 1
                log.warning("gdelt_request_failed", ticker=ticker, reason=type(exc).__name__)
                if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code == 429:
                    break
                continue
            # GDELT returns plain text for 429s and for some malformed-query 200s, so the
            # body is not always JSON. Guard the parse: a bad chunk must not discard the
            # documents an earlier chunk already returned, and must not fail the collector.
            if resp.status_code != 200:
                log.warning(
                    "gdelt_non_200_skipped",
                    ticker=ticker,
                    status=resp.status_code,
                    body=resp.text[:200],
                )
                rejected += 1
                continue
            try:
                data = resp.json()
            except ValueError:
                log.warning(
                    "gdelt_non_json_body_skipped",
                    ticker=ticker,
                    content_type=resp.headers.get("content-type"),
                    body=resp.text[:200],
                )
                rejected += 1
                continue
            if not isinstance(data, dict) or not isinstance(data.get("articles"), list):
                rejected += 1
                continue
            articles = data["articles"]
            for art in articles:
                title = art.get("title")
                url = art.get("url")
                seendate = art.get("seendate")
                # domain normalization via urlparse hostname lower and www. strip
                domain = normalize_domain(url)
                if domain is None and art.get("domain"):
                    # fallback to domain field lowercased stripped www.
                    d = str(art.get("domain")).lower()
                    if d.startswith("www."):
                        d = d[4:]
                    domain = d or None

                published_at = parse_seendate(seendate)

                # content_hash as sha256(lower title | external_id or url) per base.content_hash
                # external_id is url for GDELT
                ch = content_hash(title, url, url)

                if ch in seen_hashes:
                    continue
                seen_hashes.add(ch)

                doc = RawDocument(
                    ticker=ticker,
                    source="gdelt",
                    doc_type="news",
                    title=title,
                    body=title,
                    url=url,
                    domain=domain,
                    external_id=url,
                    published_at=published_at,
                    content_hash=ch,
                    # Record which pillar's theme query surfaced this document. Phase 2 may use
                    # it as a prior; it is NOT a substitute for the FinBERT-ESG classifier.
                    raw_json=json.dumps({**art, "_gdelt_pillar": pillar}),
                )
                docs.append(doc)

        # A source that produced nothing because the API refused every query is a FAILURE,
        # not an empty result. Raising here lets safe_fetch record status=failed with the
        # reason, instead of writing status=ok / n_fetched=0 — which is what "skip the bad
        # chunk" alone produced, and is total failure disguised as success.
        if rejected and not docs:
            raise RuntimeError(
                f"GDELT rejected all {rejected} quer{'y' if rejected == 1 else 'ies'} "
                f"for {ticker}; zero documents collected"
            )
        if rejected:
            self.partial_reason = f"GDELT returned incomplete results ({rejected} rejected requests)"
            log.warning("gdelt_partial_collection", ticker=ticker, rejected=rejected, collected=len(docs))
        return docs
