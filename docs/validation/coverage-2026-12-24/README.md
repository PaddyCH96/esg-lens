# US company coverage study · 24 December 2026

**121 of 150 companies scored initially (80.7%). After follow-up searches,
147 scored (98.0%).** The baseline cleared the 120-company target and the
expanded run exceeded the 85–90% goal. Both figures measure availability.
Only 30 companies qualified on all three pillars. Another 55 qualified on
two and 62 on one. No external ratings were used or validated.

## Coverage by sector and source

Each cell shows **scored / missing**. The final RSS column includes the
baseline. Secondary columns are separate, so the same issuer can appear
in more than one column.

| Sector | Sample | RSS 90 days | RSS expanded | GDELT bulk | SEC litigation |
|---|---:|---:|---:|---:|---:|
| All | 150 | 121 / 29 | 147 / 3 | 1 / 149 | 0 / 150 |
| Communication Services | 13 | 11 / 2 | 13 / 0 | 0 / 13 | 0 / 13 |
| Consumer Defensive | 13 | 10 / 3 | 13 / 0 | 0 / 13 | 0 / 13 |
| Consumer Discretionary | 14 | 12 / 2 | 14 / 0 | 1 / 13 | 0 / 14 |
| Energy | 13 | 8 / 5 | 13 / 0 | 0 / 13 | 0 / 13 |
| Financial Services | 14 | 14 / 0 | 14 / 0 | 0 / 14 | 0 / 14 |
| Healthcare | 15 | 13 / 2 | 15 / 0 | 0 / 15 | 0 / 15 |
| Industrials | 14 | 13 / 1 | 14 / 0 | 0 / 14 | 0 / 14 |
| Materials | 13 | 8 / 5 | 11 / 2 | 0 / 13 | 0 / 13 |
| Real Estate | 13 | 9 / 4 | 12 / 1 | 0 / 13 | 0 / 13 |
| Technology | 15 | 14 / 1 | 15 / 0 | 0 / 15 | 0 / 15 |
| Utilities | 13 | 9 / 4 | 13 / 0 | 0 / 13 | 0 / 13 |

RSS returned 9,126 company-document pairs at baseline. After expansion,
11,867 pairs yielded 3,693 accepted signals. Searching up to one year back
recovered 12 companies. Workplace and safety searches recovered seven more,
environmental searches six and oversight searches one. Each number is
incremental and depends on the search order.

The 14:15 UTC GDELT archive returned 105 candidate matches across 33 issuers.
Only Nike qualified. Short ticker matches can be unrelated words. The SEC
litigation feed returned zero matches. Both collectors completed for all 150
issuers. A single 15-minute GDELT batch and a rolling SEC feed cannot measure
annual source coverage or establish the absence of litigation.

### Why three companies remained unscored

Each retained just two signals after filtering. Even combined across pillars,
their evidence weights were below 1.0.

| Issuer | Documents | Entity mismatch | Duplicate | Failed relevance | Evidence weight |
|---|---:|---:|---:|---:|---:|
| LIN | 41 | 29 | 1 | 9 | 0.713 |
| MLM | 42 | 17 | 0 | 23 | 0.602 |
| HST | 140 | 87 | 4 | 47 | 0.623 |

### Review of the 11 original gaps

All 11 had retrieved headlines in the pilot. Its saved results lack per-item
exclusion reasons, so the original failures cannot be attributed to one gate.
Each now clears the threshold in 90 days. The longer window added evidence for
all 11. Changes in dates, query names and returned articles prevent a causal
claim about alias matching alone.

| Ticker | Pilot docs | 90d docs | 90d signals | 90d score | 365d docs | 365d signals | 365d score |
|---|---:|---:|---:|---:|---:|---:|---:|
| ADBE | 59 | 78 | 39 | 17.29 | 124 | 53 | 19.76 |
| ORCL | 65 | 86 | 38 | 37.14 | 186 | 76 | 38.46 |
| QCOM | 54 | 70 | 25 | 48.17 | 115 | 42 | 49.69 |
| PFE | 69 | 66 | 25 | 36.66 | 115 | 47 | 34.81 |
| MRK | 43 | 70 | 15 | 57.95 | 117 | 35 | 50.35 |
| ABBV | 45 | 66 | 7 | 52.28 | 111 | 16 | 53.02 |
| AMGN | 54 | 63 | 15 | 50.60 | 111 | 29 | 46.29 |
| WFC | 49 | 76 | 28 | 31.49 | 174 | 77 | 28.34 |
| XOM | 63 | 70 | 32 | 41.74 | 170 | 87 | 40.89 |
| SBUX | 50 | 92 | 58 | 24.42 | 192 | 133 | 28.75 |
| NFLX | 63 | 84 | 41 | 15.31 | 184 | 101 | 23.46 |

### Coverage bias

Financial services started at 14/14, while energy and materials each started
at 8/13. Two of the three remaining gaps are in materials. Large, familiar
issuers and English-language US news are overrepresented. Common names can
pick up unrelated stories, and strict legal names can miss valid mentions.
Selective follow-ups give initially sparse companies more search opportunities
and different topic mixes. The expanded scores therefore have uneven time
windows and should not be used as a controlled ranking or accuracy benchmark.

## Study design

The [frozen sample](../../../config/coverage.csv) includes every company from the
[18 December pilot](../2026-12-18.json). We chose the other 100 by sector, favouring
recognisable US-listed issuers. The sample is purposive and roughly sector-balanced.
Financial Services maps to financials and Consumer Defensive to consumer staples in
the scoring configuration. Sector labels are research assignments. A US listing does
not imply US incorporation.

[Initial issuer checks](https://github.com/PaddyCH96/esg-lens/actions/runs/51601789126)
found that AVB and EQR no longer resolved after a merger. Host Hotels & Resorts
and Iron Mountain replaced them before real estate scoring. IBM required its full
legal name for litigation matching. The [final check](https://github.com/PaddyCH96/esg-lens/actions/runs/51602281987)
returned 150 distinct SEC CIKs. CIKs verify the ticker mapping. They cannot
establish that an ambiguous news mention refers to the right company.

### Search and scoring rules

1. Use the same 90-day Google News RSS query for all 150 companies with the
   registered names and aliases. Match entities, remove duplicates and classify
   with the application pipeline. Fix one UTC cutoff for all RSS scores.
2. For every unscored issuer and every original pilot gap, search the prior
   portion of a 365-day window with the same topic terms. Rescore cumulatively.
3. For issuers still missing, try recent workplace and product safety terms,
   then environmental terms, then governance and oversight terms. Stop at
   the first qualifying composite or after all four follow-ups. The exact
   queries are in [the study script](../../../scripts/coverage_study.py).
4. Keep production relevance, source weights, 90-day news half-life and
   minimum evidence of 1.0 per pillar. A composite needs at least one eligible
   pillar. A missing pillar stays null. A company with no eligible pillar
   keeps a null composite and stays in the denominator.
5. Independently score GDELT bulk and SEC litigation, with a separate cutoff
   for the GitHub runner. Neither enters the RSS improvement count. This
   comparison covers the feeds actually observed. EDGAR supplied identifiers
   only. Yahoo metadata and the unavailable GDELT DOC search are outside this run.

The live RSS collection and inference processes initially competed for a SQLite
write lock. MRNA and BAC were retried successfully. The saved collection counts
include both failed attempts. The published script serializes writes.

### Files and reproduction

- [Summary](summary.json) gives the cutoffs, configuration and sample hashes,
  source and sector counts, and collection attempts.
- [Issuer results](companies.jsonl) give per-stage scores, pillar values,
  document counts, confidence, exclusions, CIKs and nulls.
- [RSS evidence](google_rss.csv) records each accepted company-document pair
  once at first inclusion. Use all stages up to the one being replayed. The
  content hash identifies the item without republishing headline text. The
  ledger includes evidence below the pillar sufficiency threshold.
- [Secondary observations](secondary.jsonl) start with the cutoff and config
  hash. Each subsequent record contains one issuer. Document entries store
  the content hash, UTC timestamp and archive name. GDELT dates are observation times.

From the repository root, use the [model setup](../../model-setup.md) for live runs.
To check the published results offline with the development dependencies, run

```sh
python -m pytest -q tests/unit/test_coverage_study.py tests/unit/test_coverage_snapshot.py
```

The replay checks every RSS stage from the recorded weights, sentiment and
severity. It does not rerun classification. Live feeds change and may truncate
results. For a fresh study use a new directory, a valid SEC contact in
`USER_AGENT` and network access to Google News, SEC and GDELT. The same study
directory resumes completed stages. Never mix runs with different sample files.

```sh
set -eo pipefail
mkdir -p data/new-study/report
python -m scripts.coverage_study --directory data/new-study
python -u -m scripts.coverage_sources | sed -n 's/^OBS //p' > data/new-study/report/secondary.jsonl
python -m scripts.coverage_report --directory data/new-study data/new-study/report
```

The manual Secondary coverage study workflow can supply the OBS lines when
the workspace blocks SEC and GDELT. Keep the raw SQLite database local.
