# ESG Lens release status

The [external comparison](validation/benchmark-2026-12-24/README.md) satisfies
VAL-02 with 68 genuine pairs and Spearman 0.097. Agreement with WBA Nature is
weak. [December 28](validation/2026-12-28.md) adds a scoring audit and a 300-headline review. Both independent reviews are pending.

See [the acceptance matrix](v1-acceptance.md) for all 54 requirements and their evidence.
The dashboard, RSS sources and packaging are accepted additions to the original backend scope.

## Verified behavior

- Collector networking uses the inherited proxy/NO_PROXY/CA settings inside cache and rate limiting.
- Both public FinBERT models run real CPU inference and restart from cache in offline mode.
- Versioned fuzzy entity matching and conservative near-duplicate detection retain rejected signals.
- Typed domain failures, response schemas and read-only services preserve API behavior.
- Offline tests cover persistence, collectors, scoring, jobs, schemas, errors and recovery.
- Browser smoke checks cover submission, evidence, export, invalid input, refresh and mobile layout.

## Remaining work

- GDELT DOC search timed out on GitHub runners. Google News and GDELT bulk are configured as alternatives.
- Evaluate classification and sentiment on real, independently annotated evidence.

GitHub Actions verified clean environment recovery. Workspace snapshot restoration is optional and unverified.

Authentication, public hosting, non-US/non-English coverage, fine tuning, greenwashing models and
job cancellation remain outside v1. Synthetic diagnostics do not establish real-world model accuracy.

## Current validation record

The [December 24 coverage study](validation/coverage-2026-12-24/README.md) scored
121 of 150 US-listed companies initially and 147 after additional searches.
Only 30 had evidence for all three pillars. LIN, MLM and HST remain unscored.
The separate WBA comparison includes supplemental companies.

[December 24 report](validation/2026-12-24.md) covers Yahoo, RSS, SEC and fresh-runner recovery.

[December 18 report](validation/2026-12-18.json): 131 tests passed; both 25-company
live jobs completed, 39 scored / 11 insufficient; repeat inputs added no duplicate
rows. Fifty headlines took 3.46 seconds on CPU. External benchmark pairs: zero.
