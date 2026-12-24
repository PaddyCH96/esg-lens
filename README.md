# ESG Lens

ESG Lens is a local research tool for exploring environmental, social, and governance signals for US-listed companies. It collects public evidence, classifies it with CPU-based NLP, and exposes scores and their sources through a browser dashboard and FastAPI.

## Working prototype

[![Animated clip of the working ESG Lens prototype — click for full video](docs/demo/preview.gif)](https://github.com/PaddyCH96/esg-lens/blob/main/docs/demo/prototype.webm)

**16-second animated preview · Click above to watch the full recording.**

Recorded November 7, 2026. This clip shows the running prototype, not a mockup.

[Watch the working prototype (WebM)](docs/demo/prototype.webm) · [Recording details](docs/demo/recording.json)

The recording exercises the running FastAPI application with live Google News RSS evidence and real
CPU inference. It shows portfolio analysis, company scores, missing evidence, source documents,
methodology, JSON export, and refresh recovery. Source availability and scores change over time.

[External benchmark](docs/validation/benchmark-2026-12-24/README.md) · **68 matched companies, Spearman ρ = 0.097** against the World Benchmarking Alliance 2026 Nature Benchmark. The 95% bootstrap interval (−0.173 to 0.348) includes zero. Agreement was weak. The [six charts](docs/validation/benchmark-2026-12-24/charts.svg) show sector differences and outliers. Real-evidence NLP evaluation is next.

The earlier published release passed 111 tests, browser checks, a Docker build and container smoke test in [this CI run](https://github.com/PaddyCH96/esg-lens/actions/runs/42389099398).

## Release features

- Browser dashboard with portfolio jobs, progress, refresh recovery and responsive mobile layout.
- Environmental, social and governance scores, confidence, penalties, evidence coverage and history.
- Source documents with inclusion/exclusion reasons, safe outbound links and JSON result export.
- Configurable NLP/scoring, SQLite persistence, source caching, duplicate suppression and partial failures.
- Automated offline tests, browser checks, live validation, MIT license and reproducible video capture.

## What is ESG?

ESG stands for **Environmental, Social, and Governance**. Environmental covers areas such as emissions and pollution. Social covers how companies affect workers, customers, and communities. Governance covers board oversight, executive pay, and business conduct.

![What is ESG? Environmental, Social, and Governance with examples](docs/images/esg-pillars.svg)

## How it works

ESG Lens collects recent headlines from Google News RSS, filing sections from SEC EDGAR, and company metadata from Yahoo Finance. GDELT and SEC litigation RSS are optional sources. FinBERT classifies ESG topics and estimates financial sentiment. A separate controversy lexicon captures terms that triggered a penalty.

![Source documents become classified evidence and auditable scores](docs/images/evidence-trail.svg)

The API returns confidence alongside the score, identifies missing pillars, and links the strongest contributions to their source documents. If evidence is too thin, it returns `insufficient_data` and a null score. Each score keeps an evidence snapshot and a hash of the scoring configuration used to produce it.

## Run locally

Use Python 3.11 or 3.12 and run these commands from the repository root. The first model startup downloads the NLP weights. The application runs on CPU and the default sources require no paid API keys.

```bash
git clone https://github.com/PaddyCH96/esg-lens.git
cd esg-lens
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
# Linux only, install the CPU wheel before installing the project:
# python -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.6.0
python -m pip install -e '.[nlp,dev]'
python -m spacy download en_core_web_sm
cp .env.example .env
```

Set `CONTACT_EMAIL` and `USER_AGENT` in `.env` with your own contact address before using EDGAR. Then run:

```bash
uvicorn esg_lens.api.main:app --host 127.0.0.1
```

Open [the dashboard](http://127.0.0.1:8000) or [the interactive API docs](http://127.0.0.1:8000/docs). The dashboard defaults to Google News RSS; SEC and other sources can be selected explicitly. The app initialises SQLite at startup. Wait for `GET /api/v1/healthz` to return 200 before submitting a job. A persistent 503 means model startup did not finish successfully. Check the server log for details.

## Analyse a portfolio

```bash
curl -s http://127.0.0.1:8000/api/v1/portfolio/analyze \
  -H 'Content-Type: application/json' \
  -d '{"tickers":["AAPL","XOM"]}'
```

1. Poll the URL in `links.status` until the job finishes.
2. Open `/api/v1/company/XOM/score` to see the composite, confidence, pillars, and source links.
3. Use `/api/v1/company/XOM/documents` to inspect evidence and exclusion reasons or `/api/v1/company/XOM/history` to compare runs.

Use `"sources": ["google_rss", "edgar", "yfinance", "sec_litigation"]` to include SEC
litigation notices. To use GDELT, add `gdelt` explicitly. Google News RSS is best effort and
can return Google wrapper links. Evidence identifies those links and records the publisher
when available. The score response includes the earliest and latest stored dates for each
source. The analysis window can be wider than the evidence the feed actually returned.

For key-free news collection, use `"sources": ["google_rss", "gdelt_bulk"]`.
This skips the GDELT DOC search API. Selecting `gdelt` automatically adds both
feeds if search fails or returns partial results. Each selected source runs once
per company. A successful empty search does not trigger fallback. Check
`/api/v1/sources/health` for the separate provider outcomes.

GDELT bulk reads the latest 15-minute English Global Knowledge Graph (GKG)
batch. It matches issuer names and tickers in page titles. Its timestamp is
the GDELT observation time. It does not backfill a historical lookback window.
A batch may contain no matching headlines. Google News can still supply evidence
if both GDELT services are unavailable.

Results can be partial when a source fails. The job response shows which tickers were affected. The portfolio average gives equal weight to companies with a score.

## Tests and validation

```bash
# The reserved .test address is only for mocked HTTP requests in the suite.
USER_AGENT='ESG Lens offline tests (ci@esg-lens.test)' python -m pytest -q
python scripts/sensitivity.py
```

The worked scoring fixture and API flow tests run with recorded documents or stub inference. They exercise scored and unscored results, duplicate analysis, evidence retrieval, and job recovery. After collecting live scores, the sensitivity command perturbs each category and pillar weight by ±25%, then reports rank stability, the largest score movement, and benchmark rank correlation for up to 50 stored companies. An empty, constant, or insufficient sample has no correlation value.

### Live validation results

The [December 24 coverage study](docs/validation/coverage-2026-12-24/README.md) scored
121 of 150 US-listed companies initially and 147 after additional searches.
Only 30 had evidence for all three pillars. LIN, MLM and HST remain unscored.
The separate external comparison is reported above.

A clean Linux checkout on November 7, 2026 passed **105 tests** and ran the API with the real
CPU models. Google News RSS returned evidence for both tickers. Yahoo Finance metadata requests
failed, so the job reported partial success. The repeat run left the database at 43 raw documents
and 42 signals.

| Company | Source | Documents used in the analysis | Observed coverage (UTC) | Outcome |
|---|---|---:|---|---|
| Apple (AAPL) | Google News RSS | 18 | Aug 28 – Nov 6, 2026 | Scored |
| Exxon Mobil (XOM) | Google News RSS | 24 | Aug 14 – Nov 4, 2026 | Insufficient evidence to assign a score |

The initial two-company job took **6.0 seconds** after model startup, and the repeat took **3.0
seconds**. Across the full 17-company sample, 12 companies received a score. Across 58 weight
perturbations, the lowest rank correlation with the baseline was **0.979** and the largest score
movement was **3.38 points**. No paired external ESG ratings were available, so external
correlation is unreported. These are results from one run, with source and publisher coverage
specific to the query window.

The live SEC litigation feed and EDGAR filings for both companies were checked directly. The hosted
API run used Google News RSS and Yahoo Finance. To include the SEC collectors in a local rerun, set
a real SEC contact in `.env` and run the following while the API is up:

```bash
python -m scripts.live_validation --edgar --benchmark
```

Google News RSS is intended for personal, non-commercial use. Use SEC sources or another
appropriately licensed provider for other uses.

[Clean checkout, test output and validation report](https://github.com/PaddyCH96/esg-lens/actions/runs/42381493995).

## Limitations

- The pipeline focuses on English evidence and US-listed companies. GDELT coverage and headline-level classification can miss context and underrepresent less covered companies.
- Filings are self-reported and may contain selective disclosure or greenwashing. Financial sentiment can differ from the ESG impact of an event. The controversy matcher can miss context.
- The methodology uses configurable judgment-based weights. News, filings, and external ratings can update on different schedules. External scores are shown for comparison only, and providers may use opposite score directions.
- ESG Lens is a transparent research signal. Its results are not audited ratings or investment advice.

[Release status](docs/release-status.md) · [Methodology](docs/scoring_methodology.md) · [API contract](docs/api_design.md) · [Research notes](docs/research_notes.md) · [MIT license](LICENSE)


## Browser checks and recording

With the API running and models ready:

```bash
npm install --no-save --package-lock=false playwright@1.56.1
npx playwright install chromium
node scripts/record_demo.cjs
```

The script checks portfolio submission, evidence retrieval, company switching, JSON export, missing
companies, invalid tickers, mobile overflow, and job monitoring after refresh. It records a WebM and
screenshots under `docs/demo/`. Live validation is manual in GitHub Actions; the offline suite and
synthetic browser checks run on every pull request and main-branch push. Synthetic tests do not
claim model accuracy. Run one Uvicorn worker, bound to localhost; authentication and public hosting
are outside this local single-user release.

## Model quality diagnostics and provider reliability

Run `python -m scripts.evaluate_labels` after installing the NLP dependencies. It writes
`label-evaluation.json` with accuracy, macro F1, per-category precision/recall, a confusion matrix,
and every misclassification. The 18 examples are authored synthetic, AI-labelled diagnostics;
they are **not independently human-reviewed ground truth**, and cannot establish real-world
scoring accuracy. Human annotation and a representative held-out corpus remain required.

Yahoo metadata is reused for seven days unless `force_refresh` is requested. A failed refresh is
reported even when old company metadata exists. Existing metadata remains available. The read-only
`/api/v1/sources/health` endpoint exposes the latest recorded document-collector attempt per
company/provider, including timestamps and errors; it is not a live uptime probe. Yahoo metadata attempts are included. SEC live validation still requires an operator's real contact.

## One-command container startup

Run `docker compose up --build`, then open http://localhost:8000. The first build installs CPU
models and dependencies; initial API startup downloads FinBERT weights. The status badge shows
when models are ready. Database and model caches persist in named volumes. Set a real USER_AGENT
contact before enabling SEC sources. The port binds only to localhost.

## Evidence quality and shareable demo

Identical news headlines (ignoring punctuation/case) are counted once across publishers, preferring
higher-tier sources. This conservative rule does not detect paraphrased syndication. Provider health
is visible in the dashboard, including failed or cached Yahoo metadata attempts.

The recorded demo landing page is `docs/demo/index.html`; serve that directory using any static
host. It explicitly dates the recording and does not pretend to run live inference. The working
video remains available directly from this repository. Public hosting is not configured automatically.

### Observed model diagnostic result

On November 7, 2026, real CPU inference classified all 18 synthetic examples correctly
(accuracy 1.00, macro F1 1.00). These simple authored examples are a regression diagnostic,
not a representative held-out human-labelled benchmark. See [full report](docs/label-evaluation.json)
and [live run](https://github.com/PaddyCH96/esg-lens/actions/runs/42388505935).

## Original v1 completion gates

The [acceptance matrix](docs/v1-acceptance.md) tracks all 54 original requirements
and distinguishes offline verification from live source validation. The dashboard,
RSS collectors and packaging remain accepted extensions.

Use [model preparation](docs/model-setup.md) to verify real CPU inference and an
offline restart before serving. Collector requests honor inherited HTTP proxies,
NO_PROXY and CA trust through both the cache and refresh paths. News duplicates
remain stored with `included=false` and `exclusion_reason=duplicate`; conservative
near-duplicate matching and fuzzy organization matching use versioned YAML gates.

### External benchmark

VAL-02 requires 50 genuine pairs and a defined Spearman coefficient. The
[held-out comparison](docs/validation/benchmark-2026-12-24/README.md) meets
that requirement with 33 original and 35 additional companies. The WBA
Nature Benchmark focuses on nature, governance and social performance.
See [source attribution](docs/benchmark-sources.md) and [evaluation rules](docs/benchmark-protocol.md).

Replay offline with `python -m scripts.benchmark_replay`. For a different
database, supply an explicit configuration hash and a CSV with
`ticker,score,provider,as_of,higher_is_better,source_url`. Optional columns
`cik,issuer,scale` support issuer and scale checks. Verify mappings and
publication rights before import. Use `--continuous` only for interval scales.

```sh
python -m scripts.benchmark --ratings /path/to/real-ratings.csv --config-hash YOUR_HASH --output benchmark.json
```

The database is opened read-only. The most recent selected window per ticker
must have a valid score. Ratings dated after its UTC end date or more than
365 days earlier are excluded. A single provider and direction are required.
Below 50 matches, any coefficient is exploratory and the command exits nonzero.
A constant sample has no defined rank correlation. Reports include exclusions,
paired values and an SVG comparison when at least two pairs exist.

### Completion validation — December 18, 2026 (UTC)

The current working revision passed **131 offline tests**. Real Google News RSS
analysis completed for a fixed 50-company cohort: **39 scored, 11 insufficient
data**, with both 25-company jobs completing successfully. The AAPL/XOM initial
run took **9.1 seconds**, and its cached repeat took **3.0 seconds** with unchanged
document and signal counts. Apple scored **38.15 with confidence 0.261**; Exxon
Mobil remained **null with confidence 0.138**. Missing scores are not zeros.

Across 58 ±25% category/pillar-weight perturbations on the 39 scored companies,
the lowest baseline rank correlation was **0.9953**, and the largest score
movement was **3.71 points**. This is a weight-stability diagnostic, not evidence
that composites are comparable across sectors. Warmed processing of 50 collected
headlines took **3.46 seconds on CPU**, below the original 10-second target.

There were **zero paired external ratings**; external correlation was unavailable in that pilot. The later [December 24 validation](docs/validation/2026-12-24.md) verified SEC and Yahoo through GitHub Actions. GDELT DOC timed out. Browser smoke checks passed without overwriting
the published recording. [Dated report](docs/validation/2026-12-18.json) includes
company confidence, coverage, configuration hash, timings and missing data.
