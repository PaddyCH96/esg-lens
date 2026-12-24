# External agreement · 24 December 2026

**68 matched issuers. Spearman ρ = 0.097 (95% bootstrap interval -0.173 to 0.348).**
Agreement was weak and the interval includes zero. The expanded sample reduced
the original cohort estimate of 0.295 to 0.097. Scores should not be treated
as substitutes for WBA ratings. The number of observations and defined rank correlation satisfy VAL-02.
The comparison measures agreement with one nature-focused ESG benchmark.
It cannot establish general ESG accuracy or predictive performance.

![Six charts of score agreement and gaps](charts.svg)

## Held-out sample

The [protocol](../../benchmark-protocol.md) was committed before pairing.
We compared issuer composites with **World Benchmarking Alliance, 2026 Nature
Benchmark** overall scores, higher is better, under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The [source review](../../benchmark-sources.md) covers licensing, rejected data and
the four measurement areas. We transcribed published totals to [ratings.csv](ratings.csv),
added SEC identifiers and calculated statistics. The [public scoreboard](https://www.worldbenchmarkingalliance.org/benchmark/nature-benchmark)
was observed in [this run](https://github.com/PaddyCH96/esg-lens/actions/runs/51608510104).
The January 13 edition precedes the December 24 score cutoff by 345 days.
The date identifies publication of the annual assessment. News and underlying
corporate disclosures cover different periods.

- Of 150 original issuers, 115 lacked a matching WBA Nature rating. Of 35
  matched names, LIN and MLM lacked an eligible composite. The original 33
  pairs alone had ρ = 0.295.
- The [40 additional issuers](../../../config/benchmark_extension.csv) were
  selected by reviewing US listings alphabetically through Coty. This was
  a manual selection, not a comprehensive exchange screen. The list was
  [frozen before inference](https://github.com/PaddyCH96/esg-lens/commit/8fc2b5d).
  [SEC records](https://github.com/PaddyCH96/esg-lens/actions/runs/51609012571)
  verified their identities. We used Merck & Co for MRK, excluded the German
  Merck, and mapped Barrick Gold to its renamed issuer Barrick Mining.
  The extension yielded 35 additional pairs.
- All 7 matched issuers without qualifying evidence stayed null
  (ARCO, BAX, BGS, BLMN, EAT, LIN, MLM). No stale or future ratings were included. See
  [all pairs and exclusions](results.json). No model or threshold tuning was performed.

## Agreement and robustness

| Measure | Value | 95% bootstrap interval | Valid draws |
|---|---:|---:|---:|
| spearman | 0.097 | -0.173 to 0.348 | 2000 |
| kendall tau b | 0.071 | -0.115 to 0.254 | 2000 |
| pearson | 0.110 | -0.165 to 0.359 | 2000 |

We resampled paired issuers 2,000 times with seed 42. Kendall tau-b adjusts
for ties. Pearson is descriptive because the two continuous scales measure
different constructs. Intervals assume independent issuers and do not account
for shared news, model error or selection into this narrow industry sample.

| Sector | Pairs | Within-sector ρ | ρ omitting sector |
|---|---:|---:|---:|
| Consumer Defensive | 19 | 0.165 | 0.033 |
| Consumer Discretionary | 12 | -0.144 | 0.060 |
| Healthcare | 12 | 0.371 | 0.095 |
| Industrials | 2 | -1.000 | 0.145 |
| Materials | 23 | -0.201 | 0.063 |

At confidence of at least 0.5, ρ was 0.216 (32 pairs).
Below 0.5, ρ was 0.053 (36 pairs). Small sectors are
unstable. Changing one pillar weight at a time by ±25% and renormalizing
over available pillars yielded ρ from 0.085 to 0.111.
No variant was used to replace the primary result.

## Largest disagreements

Positive gaps mean ESG Lens ranked the issuer more favourably. Ranks are
within the matched sample, with average ranks for ties.

| Ticker | ESG Lens | WBA | Gap in percentile points | Confidence | Qualifying pillars |
|---|---:|---:|---:|---:|---|
| BCC | 68.75 | 5.2 | +98.5 | 0.26 | S |
| B | 26.55 | 29.0 | -88.1 | 0.63 | S |
| ADM | 28.31 | 27.3 | -80.6 | 0.53 | G |
| KR | 11.56 | 25.3 | -79.1 | 1.00 | ESG |
| BLDR | 55.92 | 7.7 | +77.6 | 0.32 | S |

Review of the highest-weight local headlines found workforce partnerships at
Boise Cascade and expansion and fundraising stories at Builders FirstSource.
Both had only a qualifying social pillar. Earnings coverage in the latter
suggests possible relevance errors. Barrick coverage featured labour and
worker safety events, ADM had litigation and safety coverage, and Kroger
coverage featured labour investigations. These are possible explanations,
not independently verified events or causal attribution. The headline
classifier and WBA disclosure assessment measure different things.
No outliers were removed.

## Reproduction

Run from the repository root with development dependencies. The offline
replay reconstructs both sets of final scores from text-free RSS signal
ledgers before loading ratings. It writes JSON and SVG to data/benchmark.

```sh
python -m scripts.benchmark_replay
python -m pytest -q tests/unit/test_benchmark.py
```

The extension uses [the same staged RSS procedure](../coverage-2026-12-24/README.md)
with the Phase 3 scoring configuration. Its [snapshots](extension.jsonl) and
[signal ledger](google_rss.csv) are frozen. For a new observation use a
separate checkout, real CPU models, Google News access and
`python -m scripts.benchmark_extension`. The export option
`python -m scripts.benchmark_replay --export-extension` replaces the extension
files and should only be used when intentionally building a new study.
Live feeds change. The manual GitHub workflows check the WBA scoreboard
and SEC issuer list independently of the scoring code.
