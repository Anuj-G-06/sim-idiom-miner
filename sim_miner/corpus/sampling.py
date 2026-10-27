"""Draw a sample that spans a star band, instead of skimming its top.

GitHub returns at most 1,000 results for any one search, and the 500-999 band
holds 11,282 Python repositories. `search_repos` asked for `sort=stars&
order=desc` and kept the first N, so every band contributed its most-starred
few. The 2026-10-05 corpus shows it exactly: all 31 survivors from 500-999 sit
between 988 and 999 stars, all 26 from 1000-2499 between 2445 and 2494.

That is not a cosmetic problem. Popularity correlates with age, age with a
conservative `requires-python`, and a conservative floor is what makes a recent
PEP ineligible. Skimming the top of each band suppresses the idioms the
benchmark exists to measure, which is why `config.yaml` has said
`frame.sample: random` for weeks. Nothing read it.

Two stages, because one query cannot see past the cap:

    split_band(lo, hi, count_of)   sub-ranges small enough to be seen whole
    choose_pages(pieces, want)     which pages to actually fetch, seeded

Splitting is what buys coverage: ten pages of `stars:500..520` reach
repositories that ten pages of `stars:500..999` never will. Then pages are
drawn across the pieces in proportion to how many repositories each holds, and
the caller pools the results and takes `want` at random.

Both functions are pure. `split_band` takes a `count_of` callable so the
partition logic is testable without the network.
"""
from __future__ import annotations

import random

CAP = 1000          # GitHub's hard ceiling on results for one search
PER_PAGE = 100
MAX_DEPTH = 12      # bisecting a 500-wide range bottoms out long before this


def split_band(lo: int, hi: int | None, count_of, cap: int = CAP,
               _depth: int = 0) -> list[tuple[int, int | None, int]]:
    """Sub-ranges of [lo, hi] each holding fewer than `cap` repositories.

    Returns (lo, hi, count) triples covering the band exactly once. A gap
    would silently exclude repositories; an overlap would double-count them
    and skew the draw toward whatever sits in the seam.

    A piece can come back OVER cap when it cannot be split further, which
    happens when thousands of repositories share one star count. It is
    returned as-is rather than hidden, so the caller can see the one part of
    the band it cannot sample evenly.
    """
    n = count_of(lo, hi)
    if n < cap or _depth >= MAX_DEPTH:
        return [(lo, hi, n)]

    if hi is None:
        # Open-ended top band: no ceiling to bisect against, so step upward
        # geometrically and leave the last piece open.
        mid = lo * 2
        return (split_band(lo, mid - 1, count_of, cap, _depth + 1)
                + split_band(mid, None, count_of, cap, _depth + 1))

    if hi <= lo:
        return [(lo, hi, n)]          # one star value, denser than the cap

    mid = (lo + hi) // 2
    return (split_band(lo, mid, count_of, cap, _depth + 1)
            + split_band(mid + 1, hi, count_of, cap, _depth + 1))


def _pages_in(count: int) -> int:
    """Pages reachable in a piece. Never past the cap: page 11 is always empty."""
    return max(1, -(-min(count, CAP) // PER_PAGE))


def choose_pages(pieces: list[tuple[int, int | None, int]], want: int,
                 seed: int, oversample: int = 3) -> list[tuple[int, int]]:
    """Which (piece index, page) to fetch, drawn across the whole band.

    Pages are picked in proportion to how many repositories each piece holds,
    so a dense sub-range contributes more than a sparse one and the pooled
    result is not weighted toward thinly-populated star values.

    `oversample` fetches more than the arithmetic minimum because the gates
    reject most of what is framed: on the 2026-10-05 run, 298 of 440. Drawing
    exactly `want` would starve every band.

    Deterministic for a seed. A corpus nobody can redraw is a corpus nobody
    can check.
    """
    rng = random.Random(seed)
    available = [(i, p) for i, (_, _, n) in enumerate(pieces)
                 for p in range(1, _pages_in(n) + 1)]
    if not available:
        return []

    need = min(len(available), max(2, -(-want // PER_PAGE) * oversample))

    # One page from every piece first. Weighting by size alone is unbiased in
    # expectation but leaves coverage to luck: splitting 500-999 yields a
    # dozen or more sub-ranges, and six weighted draws would never look at
    # most of them. A piece IS a star interval, so a missed piece is a missed
    # slice of the band, which is the thing this module exists to prevent.
    chosen: list[tuple[int, int]] = []
    for i in range(len(pieces)):
        pages = [pg for (j, pg) in available if j == i]
        if pages:
            chosen.append((i, rng.choice(pages)))

    # Then spend whatever is left in proportion to how many repositories each
    # piece holds, so a dense sub-range is not under-represented.
    rest = [a for a in available if a not in set(chosen)]
    rest_w = [pieces[i][2] for i, _ in rest]
    while rest and len(chosen) < need:
        pick = rng.choices(range(len(rest)), weights=rest_w, k=1)[0]
        chosen.append(rest.pop(pick))
        rest_w.pop(pick)
    return chosen


def parse_band(band: str) -> tuple[int, int | None]:
    """"500..999" -> (500, 999);  ">=10000" -> (10000, None)."""
    band = band.strip()
    if band.startswith(">="):
        return int(band[2:]), None
    if ".." in band:
        lo, hi = band.split("..", 1)
        return int(lo), int(hi)
    return int(band), int(band)


def band_expr(lo: int, hi: int | None) -> str:
    """The inverse, for building the search query of one piece."""
    return ">=%d" % lo if hi is None else "%d..%d" % (lo, hi)
