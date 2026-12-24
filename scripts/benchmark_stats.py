"""Paired comparisons on a single, direction-aligned rating scale."""

import math
from collections import defaultdict
from itertools import combinations
from random import Random
from statistics import correlation, quantiles

from scripts.sensitivity import ranks, spearman


def tau_b(x, y):
    concordance = nx = ny = 0
    for (a, b), (c, d) in combinations(zip(x, y, strict=True), 2):
        nx += a != c
        ny += b != d
        concordance += ((a > c) - (a < c)) * ((b > d) - (b < d))
    return concordance / math.sqrt(nx * ny) if nx and ny else None


def metrics(x, y, continuous):
    rho = spearman(x, y)
    return {
        "spearman": rho,
        "kendall_tau_b": tau_b(x, y),
        "pearson": correlation(x, y) if continuous and rho is not None else None,
    }


def bootstrap(x, y, continuous, draws=2000):
    samples = defaultdict(list)
    rng = Random(42)
    if spearman(x, y) is None:
        return {}
    for _ in range(draws):
        ids = rng.choices(range(len(x)), k=len(x))
        for name, value in metrics([x[i] for i in ids], [y[i] for i in ids], continuous).items():
            if value is not None:
                samples[name].append(value)
    result = {}
    for name, values in samples.items():
        if len(values) >= 2:
            cuts = quantiles(values, n=1000, method="inclusive")
            result[name] = {"valid": len(values), "interval95": [cuts[24], cuts[974]]}
    return result


def summary(pairs):
    return {
        "n": len(pairs),
        "spearman": spearman([r["composite"] for r in pairs], [r["aligned"] for r in pairs]),
    }


def analyze(pairs, continuous):
    x = [r["composite"] for r in pairs]
    y = [r["score"] if r["higher_is_better"] else -r["score"] for r in pairs]
    sectors = defaultdict(list)
    for row, aligned, a, b in zip(pairs, y, ranks(x), ranks(y), strict=True):
        row.update(
            aligned=aligned,
            lens_rank=a,
            external_rank=b,
            gap_pp=100 * (a - b) / (len(x) - 1) if len(x) > 1 else None,
        )
        sectors[row["sector"]].append(row)
    return {
        **metrics(x, y, continuous),
        "bootstrap": bootstrap(x, y, continuous),
        "sectors": {s: summary(group) for s, group in sorted(sectors.items())},
        "without_sector": {
            s: summary([r for r in pairs if r["sector"] != s]) for s in sorted(sectors)
        },
        "confidence_at_least_half": summary([r for r in pairs if r["confidence"] >= 0.5]),
        "confidence_below_half": summary([r for r in pairs if r["confidence"] < 0.5]),
        "original": summary([r for r in pairs if r.get("cohort") == "original"]),
        "outliers": [r["ticker"] for r in sorted(pairs, key=lambda r: -abs(r["gap_pp"] or 0))[:5]],
    }
