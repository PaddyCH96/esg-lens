# v1 acceptance matrix

Original contract: `.planning/REQUIREMENTS.md` and `docs/handoff_to_backend.md`.
Approved extensions: preserve dashboard, RSS collectors, packaging and evidence snapshots.
The [external comparison](validation/benchmark-2026-12-24/README.md) satisfies VAL-02. Historical checklists are not current verification.

Status records distinguish offline assertions from live validation. Source availability is never inferred from fixture success.

| Requirement | Status / verification | Evidence |
|---|---|---|
| SCAF-01 | Verified with accepted layout extensions (dashboard and packaging). | `config.py; tests/unit/test_config.py; logging.py` |
| SCAF-02 | Implemented; offline suite and code inspection support contract. | `config.py; tests/unit/test_config.py; logging.py` |
| SCAF-03 | Implemented; offline suite and code inspection support contract. | `config.py; tests/unit/test_config.py; logging.py` |
| SCAF-04 | Implemented; offline suite and code inspection support contract. | `config.py; tests/unit/test_config.py; logging.py` |
| SCAF-05 | Implemented; offline suite and code inspection support contract. | `config.py; tests/unit/test_config.py; logging.py` |
| DATA-01 | Verified with accepted score_snapshots table extension and RSS migration. | `db/schema.sql; db/engine.py; tests/unit/test_schema.py` |
| DATA-02 | Implemented; offline suite and code inspection support contract. | `db/schema.sql; db/engine.py; tests/unit/test_schema.py` |
| DATA-03 | Verified with accepted google_rss/sec_litigation source extensions. | `db/schema.sql; db/engine.py; tests/unit/test_schema.py` |
| DATA-04 | Implemented; offline suite and code inspection support contract. | `db/schema.sql; db/engine.py; tests/unit/test_schema.py` |
| COLL-01 | Verified offline: cache, refresh, retry, proxy routing and per-host limiter. | `collectors/; tests/integration/test_backfill.py; tests/unit/test_http_client.py` |
| COLL-02 | Implemented; offline suite and code inspection support contract. | `collectors/; tests/integration/test_backfill.py; tests/unit/test_http_client.py` |
| COLL-03 | DOC connection timed out. Approved fallback through Google News and GDELT GKG bulk. Live archive parsed with no matching titles in the observed batch. | `collectors/; tests/integration/test_backfill.py; tests/unit/test_http_client.py` |
| COLL-04 | [SEC through GitHub Actions](validation/2026-12-24.md#sec-rerun-with-operator-contact). Seven EDGAR documents, no matching litigation notices. Positive notice matching verified by fixture. | `collectors/; tests/integration/test_backfill.py; tests/unit/test_http_client.py` |
| COLL-05 | Passed on GitHub Actions with yfinance 0.2.66. [Live metadata, cache hits and forced refresh](validation/2026-12-24-actions.json) for both issuers. | `collectors/; tests/integration/test_backfill.py; tests/unit/test_http_client.py` |
| COLL-06 | Implemented; offline suite and code inspection support contract. | `collectors/; tests/integration/test_backfill.py; tests/unit/test_http_client.py` |
| COLL-07 | Implemented; offline suite and code inspection support contract. | `collectors/; tests/integration/test_backfill.py; tests/unit/test_http_client.py` |
| NLP-01 | Implemented; offline suite and code inspection support contract. | `nlp/pipeline.py; nlp/entity.py; tests/unit/test_completion_gates.py; tests/integration/test_release_flow.py` |
| NLP-02 | Verified helpers and cross-batch pipeline gates; excluded duplicates persist with the existing duplicate reason. | `nlp/pipeline.py; nlp/entity.py; tests/unit/test_completion_gates.py; tests/integration/test_release_flow.py` |
| NLP-03 | Verified conservative fuzzy organization matching and pipeline entity-mismatch audit trail. | `nlp/pipeline.py; nlp/entity.py; tests/unit/test_completion_gates.py; tests/integration/test_release_flow.py` |
| NLP-04 | Implemented; offline suite and code inspection support contract. | `nlp/pipeline.py; nlp/entity.py; tests/unit/test_completion_gates.py; tests/integration/test_release_flow.py` |
| NLP-05 | Implemented; offline suite and code inspection support contract. | `nlp/pipeline.py; nlp/entity.py; tests/unit/test_completion_gates.py; tests/integration/test_release_flow.py` |
| NLP-06 | Implemented; offline suite and code inspection support contract. | `nlp/pipeline.py; nlp/entity.py; tests/unit/test_completion_gates.py; tests/integration/test_release_flow.py` |
| NLP-07 | Implemented; offline suite and code inspection support contract. | `nlp/pipeline.py; nlp/entity.py; tests/unit/test_completion_gates.py; tests/integration/test_release_flow.py` |
| NLP-08 | Implemented; offline suite and code inspection support contract. | `nlp/pipeline.py; nlp/entity.py; tests/unit/test_completion_gates.py; tests/integration/test_release_flow.py` |
| SCOR-01 | Implemented; offline suite and code inspection support contract. | `scoring/; db/scoring.py; tests/unit/test_scoring_fixture.py` |
| SCOR-02 | Implemented; offline suite and code inspection support contract. | `scoring/; db/scoring.py; tests/unit/test_scoring_fixture.py` |
| SCOR-03 | Implemented; offline suite and code inspection support contract. | `scoring/; db/scoring.py; tests/unit/test_scoring_fixture.py` |
| SCOR-04 | Implemented; offline suite and code inspection support contract. | `scoring/; db/scoring.py; tests/unit/test_scoring_fixture.py` |
| SCOR-05 | Implemented; offline suite and code inspection support contract. | `scoring/; db/scoring.py; tests/unit/test_scoring_fixture.py` |
| SCOR-06 | Verified four-peer null and five-peer percentile, restricted to matching methodology and sector. | `scoring/; db/scoring.py; tests/unit/test_scoring_fixture.py` |
| SCOR-07 | Implemented; offline suite and code inspection support contract. | `scoring/; db/scoring.py; tests/unit/test_scoring_fixture.py` |
| SCOR-08 | Implemented; offline suite and code inspection support contract. | `scoring/; db/scoring.py; tests/unit/test_scoring_fixture.py` |
| API-01 | Implemented; offline suite and code inspection support contract. | `api/main.py; api/reads.py; api/schemas.py; tests/integration/test_release_flow.py` |
| API-02 | Implemented; offline suite and code inspection support contract. | `api/main.py; api/reads.py; api/schemas.py; tests/integration/test_release_flow.py` |
| API-03 | Implemented; offline suite and code inspection support contract. | `api/main.py; api/reads.py; api/schemas.py; tests/integration/test_release_flow.py` |
| API-04 | Implemented; offline suite and code inspection support contract. | `api/main.py; api/reads.py; api/schemas.py; tests/integration/test_release_flow.py` |
| API-05 | Implemented; offline suite and code inspection support contract. | `api/main.py; api/reads.py; api/schemas.py; tests/integration/test_release_flow.py` |
| API-06 | Implemented; offline suite and code inspection support contract. | `api/main.py; api/reads.py; api/schemas.py; tests/integration/test_release_flow.py` |
| API-07 | Implemented; offline suite and code inspection support contract. | `api/main.py; api/reads.py; api/schemas.py; tests/integration/test_release_flow.py` |
| API-08 | Implemented; offline suite and code inspection support contract. | `api/main.py; api/reads.py; api/schemas.py; tests/integration/test_release_flow.py` |
| ERR-01 | Implemented; offline suite and code inspection support contract. | `errors.py; api/main.py; tests/integration/test_release_flow.py` |
| ERR-02 | Implemented; offline suite and code inspection support contract. | `errors.py; api/main.py; tests/integration/test_release_flow.py` |
| ERR-03 | Implemented; offline suite and code inspection support contract. | `errors.py; api/main.py; tests/integration/test_release_flow.py` |
| ERR-04 | Implemented; offline suite and code inspection support contract. | `errors.py; api/main.py; tests/integration/test_release_flow.py` |
| JOBS-01 | Implemented; offline suite and code inspection support contract. | `jobs/runner.py; tests/integration/test_release_flow.py` |
| JOBS-02 | Implemented; offline suite and code inspection support contract. | `jobs/runner.py; tests/integration/test_release_flow.py` |
| JOBS-03 | Implemented; offline suite and code inspection support contract. | `jobs/runner.py; tests/integration/test_release_flow.py` |
| OBS-01 | Implemented; offline suite and code inspection support contract. | `logging.py; tests/conftest.py; parameterized repository/route queries` |
| OBS-02 | Implemented; offline suite and code inspection support contract. | `logging.py; tests/conftest.py; parameterized repository/route queries` |
| OBS-03 | Inspected: values parameterized; dynamic identifiers are internally selected. | `logging.py; tests/conftest.py; parameterized repository/route queries` |
| OBS-04 | Implemented; offline suite and code inspection support contract. | `logging.py; tests/conftest.py; parameterized repository/route queries` |
| VAL-01 | Verified on 39 scored companies in the 50-company cohort: 58 perturbations; see dated report. | `scripts/sensitivity.py; scripts/benchmark.py; README.md` |
| VAL-02 | Verified with 68 matched WBA Nature ratings, Spearman 0.097. | `scripts/sensitivity.py; scripts/benchmark.py; README.md` |
| VAL-03 | Verified in README limitations. | `scripts/sensitivity.py; scripts/benchmark.py; README.md` |

## External prerequisites

- Published environment must permit `api.gdeltproject.org`, `www.sec.gov`, `data.sec.gov`, and required Yahoo hosts (`query1.finance.yahoo.com`, `query2.finance.yahoo.com`, `fc.yahoo.com`, `guce.yahoo.com`). The runtime change request was rejected because the published configuration excludes them. Preserve existing HF and Google News permissions.
- SEC requires the operator's real `CONTACT_EMAIL` and `USER_AGENT` through environment settings. None is configured here.
- For additional comparisons, provide an authorised external ratings CSV with `ticker,score,provider,as_of,higher_is_better,source_url`. One comparable provider/scale per report; retain each observation date; no synthetic substitutes.
- Saving installed files and model cache for future chats requires the environment setup UI; current tools cannot publish a snapshot.

## Reproduction

```sh
USER_AGENT='ESG Lens offline tests (ci@esg-lens.test)' .venv/bin/python -m pytest -q
HF_HOME=/workspace/.cache/huggingface HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 .venv/bin/python scripts/prepare_models.py
.venv/bin/python -m scripts.live_validation --base-url http://127.0.0.1:8010 --sources google_rss --benchmark --output data/validation/live.json
HF_HOME=/workspace/.cache/huggingface HF_HUB_OFFLINE=1 .venv/bin/python -m scripts.measure_nlp --output data/validation/nlp-performance.json
.venv/bin/python -m scripts.benchmark_replay
```

Live validation requires a running API and uses the same DB_PATH as that API. It intentionally writes evidence and scores; offline tests do not contact providers.

## December 18 pilot results

[2026-12-18 report](validation/2026-12-18.json): 131 offline tests passed; 50-company
live Google News cohort completed in two successful jobs, with 39 scored and 11
insufficient-data results. AAPL/XOM repeat counts were unchanged. Fifty real
headlines processed in 3.46 seconds on warmed CPU models. Sensitivity over 58
perturbations had minimum rank correlation 0.9953 and maximum movement 3.71 points.
External paired count was zero in this pilot.

API schemas live in `api/schemas.py`; query logic is in `api/reads.py`. Existing
response fields and null semantics are preserved. No database migration is needed
for the new duplicate gate: it uses the existing `duplicate` exclusion reason.
The NLP config/model version changes so new gate behavior gets new signals while
historical scores and snapshots remain intact. Source-quality preference applies
when first processing a batch; already processed signals remain version-stable.

## Initial external benchmark search

The subsequent [source assessment](benchmark-sources.md) identified the WBA Nature Benchmark.

A bounded Parallel web search found possible alternatives, not a ready comparable
50-pair dataset for this run:

- [Mendeley ESG dataset](https://data.mendeley.com/datasets/tgmppk9kkt/1) describes 72
  US industrial companies, Bloomberg/Refinitiv ratings for 2012–2021 and CC BY 4.0.
  Its historical periods cannot be treated as current ratings for the 2026 evidence
  window; constituent mapping and period alignment would require separate validation.
- [Kaggle Public Company ESG Ratings](https://www.kaggle.com/datasets/alistairking/public-company-esg-ratings-dataset)
  describes more than 700 companies and CC BY-NC-SA 4.0, but the inspected data card
  does not establish the original rating provider, observation-date semantics or
  scale direction sufficiently to import it as the release benchmark. A processing
  date alone is not a verified rating date.
- [Columbia MSCI ratings](https://columbia.redivis.com/datasets/1abw-ajxpha64x) are
  explicitly restricted to current Columbia affiliates. No such access is configured.

These findings do not establish that no suitable free dataset exists. No ratings
were fabricated, inferred from model outputs or imported without verified provenance.
