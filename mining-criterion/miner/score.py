"""Stage 3 — rank the survivors of the hard gates, then cut to the corpus.

Every term is a DENOMINATOR term: it may depend on whether a repository gives an
idiom a chance to appear, never on whether it did. A numerator term here would
guarantee the study's own conclusion and would be invisible in the output.

See ../criterion-v1.yaml `rank` and ../../docs/repo-selection.md.
"""
from __future__ import annotations


def percentile_rank(values: list[float]) -> list[float]:
    """Map each value to its rank in [0, 1]; smallest 0.0, largest 1.0.

    Tied values share the average of the ranks they span, so the result never
    depends on the order the API happened to return rows in.
    """
    n = len(values)
    if n == 0:
        return []
    if n == 1:
        return [1.0]

    order = sorted(range(n), key=lambda i: values[i])
    out = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and values[order[j + 1]] == values[order[i]]:
            j += 1
        shared = (i + j) / 2 / (n - 1)
        for k in range(i, j + 1):
            out[order[k]] = shared
        i = j + 1
    return out


def target_band(pct: float) -> float:
    """Score toward the MIDDLE of a distribution rather than the top.

    Used for size. Too small and idiom counts are noise; too large and one repo
    dominates every corpus aggregate - pydantic is ~35x requests by bytes. Peaks
    at the median and falls to zero at both tails.
    """
    return 1.0 - abs(pct - 0.5) * 2


import datetime as dt
import math
from dataclasses import dataclass, field

# The five ranking terms, from criterion-v1.yaml `rank.terms`. Equal weights,
# stated rather than tuned. Every one is a denominator term.
TERMS = ("popularity", "activity", "collaboration", "size", "longevity")


@dataclass(frozen=True)
class RepoMetrics:
    """What stage 2 measured. Nothing here can see whether an idiom is present."""
    full_name: str
    stars: int
    commits_total: int
    committers_total: int
    py_files_total: int
    first_commit: dt.date
    last_commit: dt.date

    def longevity_days(self) -> int:
        return (self.last_commit - self.first_commit).days


@dataclass(frozen=True)
class ScoredRepo:
    full_name: str
    total: float
    subscores: dict[str, float] = field(default_factory=dict)


def score_repos(repos: list[RepoMetrics]) -> list[ScoredRepo]:
    """Rank by the mean of five equally-weighted percentile terms, best first."""
    if not repos:
        return []

    raw = {
        "popularity": [math.log10(1 + r.stars) for r in repos],
        "activity": [math.log10(1 + r.commits_total) for r in repos],
        "collaboration": [math.log10(1 + r.committers_total) for r in repos],
        "size": [float(r.py_files_total) for r in repos],
        "longevity": [float(r.longevity_days()) for r in repos],
    }
    pct = {name: percentile_rank(vals) for name, vals in raw.items()}
    pct["size"] = [target_band(p) for p in pct["size"]]

    out = []
    for i, r in enumerate(repos):
        subs = {name: pct[name][i] for name in TERMS}
        out.append(ScoredRepo(r.full_name, sum(subs.values()) / len(TERMS), subs))
    return sorted(out, key=lambda s: (-s.total, s.full_name))
