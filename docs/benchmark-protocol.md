# Phase 4 evaluation protocol · 24 December 2026

Freeze before pairing or tuning. Use the World Benchmarking Alliance (WBA)
2026 Nature Benchmark total, a nature-focused sustainability score covering
governance, planet, people and core social indicators. Higher is better on
0–100. Use the 13 January 2026 public release as the observation date.
This is a comparison with an external ESG benchmark with a narrower focus
than a general financial risk rating. Keep its scores out of model inputs.

Use the Phase 3 final composites and frozen configuration from commit
8b9cea3 for all 150 issuers. Choose the most recent score for that configuration
per issuer by UTC window end, breaking ties by row ID. Accept an annual rating
only from the preceding 365 days inclusive, up to the score cutoff. Never
carry forward an older composite over a missing one. Verify issuer names
and ticker mappings, excluding unresolved or subsidiary-only matches.

If fewer than 50 qualify, extend with US-listed issuers in the same WBA
edition in alphabetical issuer order. Freeze the supplemental list before
running inference. Use the same production pipeline and staged search
rules as Phase 3. Report the original cohort separately. No selection
based on rating magnitude or agreement. All matched observations are
held out from tuning. Any later calibration needs a new independent test.

Primary statistic is midrank Spearman correlation on complete pairs after
orienting both scales higher-is-better. Report at least 50 pairs and a
defined coefficient to satisfy VAL-02, regardless of sign. Also show
Kendall tau-b, descriptive Pearson for continuous scales, 95% paired
percentile bootstrap intervals (2,000 resamples, seed 42, skip undefined
replicates), sector results, leave-one-sector-out sensitivity, confidence
subgroups and largest absolute within-sample percentile rank gaps. Treat
small groups as descriptive. Shared issuer and sector exposures can limit
the independence assumption. No causal or predictive claims.
