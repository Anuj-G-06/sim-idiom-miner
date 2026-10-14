"""Scoring primitives, shared by whatever ranks.

Two functions, no policy. The terms they are applied to live in
`rank_final.py`; keeping them separate is what lets the ranking change without
touching the arithmetic.

This module once also held a PREFILTER ranking -- five terms over GitHub API
metadata (popularity, activity, collaboration, size, longevity), used to cut
to 200 before cloning. It was removed when the pipeline was reordered to
`filter -> columns -> rank -> cut`: ranking on stars and file counts and then
cutting fixes the corpus on reputation before a single property of the code
has been measured. Stage 2 now gates only, and every survivor goes forward.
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
