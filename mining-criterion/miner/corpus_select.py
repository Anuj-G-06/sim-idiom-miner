"""Score and rank candidate repositories for a SIM corpus.

Implements stages 1-2 of the funnel in docs/repo-selection.md: the hard metadata
gates, and the popularity and complexity terms of

    S = alpha * S_coverage + beta * S_popularity + gamma * S_complexity

The coverage term needs a full SIM run per repo and so cannot be computed here;
this stage deliberately OVER-SAMPLES (default 4x the target corpus) because the
final ranking can reorder substantially once coverage is known.

    python corpus_select.py --candidates cands.json --target 25 --out manifest.json
    python corpus_select.py --search "language:python stars:>500" --target 25

Candidate JSON is a list of objects with at least `full_name`; anything the
GitHub API returns is accepted, and `--search` fetches that shape directly via
`gh`. Requires `gh` on PATH only when using --search.
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from dataclasses import dataclass, asdict, field
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Hard gates (docs/repo-selection.md). Applied before any scoring, because no
# weighting should rescue a candidate that fails one.
MIN_STARS = 50
MIN_SLOC_KB = 20          # repo `size` is in KB; below this, counts are noise
MAX_SLOC_KB = 500_000     # above this, one repo dominates every aggregate
OSI_LICENCES = {
    "mit", "apache-2.0", "bsd-2-clause", "bsd-3-clause", "isc", "mpl-2.0",
    "gpl-2.0", "gpl-3.0", "lgpl-2.1", "lgpl-3.0", "0bsd", "unlicense",
}


@dataclass
class Candidate:
    full_name: str
    stars: int = 0
    forks: int = 0
    size_kb: int = 0
    language: str | None = None
    licence: str | None = None
    archived: bool = False
    fork: bool = False
    pushed_at: str | None = None
    created_at: str | None = None

    # populated by scoring
    s_popularity: float | None = None
    s_complexity: float | None = None
    s_coverage: float | None = None          # stage 3; None until a SIM run exists
    score: float | None = None
    dropped: str | None = None               # gate name, if rejected
    notes: list[str] = field(default_factory=list)

    @classmethod
    def from_api(cls, d: dict) -> "Candidate":
        lic = (d.get("license") or {})
        return cls(
            full_name=d.get("full_name") or d.get("fullName") or d["name"],
            stars=d.get("stargazers_count", d.get("stargazerCount", 0)) or 0,
            forks=d.get("forks_count", d.get("forkCount", 0)) or 0,
            size_kb=d.get("size", 0) or 0,
            language=(d.get("language") or {}).get("name")
            if isinstance(d.get("language"), dict) else d.get("language"),
            licence=(lic.get("key") or lic.get("spdxId") or "").lower() or None,
            archived=bool(d.get("archived", d.get("isArchived", False))),
            fork=bool(d.get("fork", d.get("isFork", False))),
            pushed_at=d.get("pushed_at") or d.get("pushedAt"),
            created_at=d.get("created_at") or d.get("createdAt"),
        )


def apply_gates(c: Candidate, *, stale_days: int) -> None:
    """Set c.dropped to the first failing gate, or leave it None."""
    if c.fork:
        c.dropped = "fork"
    elif c.archived:
        c.dropped = "archived"
    elif (c.language or "").lower() != "python":
        c.dropped = f"language={c.language!r}"
    elif c.stars < MIN_STARS:
        c.dropped = f"stars<{MIN_STARS}"
    elif c.size_kb < MIN_SLOC_KB:
        c.dropped = f"size<{MIN_SLOC_KB}KB (counts would be noise)"
    elif c.size_kb > MAX_SLOC_KB:
        c.dropped = f"size>{MAX_SLOC_KB}KB (would dominate aggregates)"
    elif c.licence not in OSI_LICENCES:
        c.dropped = f"licence={c.licence!r} not OSI (corpus not redistributable)"
    else:
        age = _days_since(c.pushed_at)
        if age is not None and age > stale_days:
            c.dropped = f"inactive {age}d > {stale_days}d"


def _days_since(ts: str | None) -> int | None:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None
    return (datetime.now(timezone.utc) - dt).days


def percentile_ranks(values: list[float]) -> list[float]:
    """Rank each value in [0, 1] by its position among the others.

    Percentile rank rather than min-max: star counts and repo sizes are
    heavy-tailed, so min-max lets a single outlier compress everything else into
    the bottom few percent of the range.
    """
    n = len(values)
    if n == 0:
        return []
    if n == 1:
        return [0.5]
    order = sorted(range(n), key=lambda i: values[i])
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and values[order[j + 1]] == values[order[i]]:
            j += 1
        # average rank across ties, so equal values score equally
        r = (i + j) / 2 / (n - 1)
        for k in range(i, j + 1):
            ranks[order[k]] = r
        i = j + 1
    return ranks


def score(
    cands: list[Candidate],
    *,
    alpha: float,
    beta: float,
    gamma: float,
    target_band: bool = True,
) -> list[Candidate]:
    """Compute sub-scores and the composite for every un-dropped candidate."""
    live = [c for c in cands if c.dropped is None]
    if not live:
        return []

    # Popularity: log stars, because the raw distribution spans four orders of
    # magnitude and would otherwise make beta a tie-breaker.
    pop = percentile_ranks([math.log10(1 + c.stars) for c in live])

    # Complexity: scored toward the MEDIAN, not maximised. Too small and idiom
    # counts are noise; too large and one repo is the corpus.
    raw = percentile_ranks([float(c.size_kb) for c in live])
    cplx = [1 - abs(r - 0.5) * 2 for r in raw] if target_band else raw

    for c, p, x in zip(live, pop, cplx):
        c.s_popularity = round(p, 4)
        c.s_complexity = round(x, 4)
        if c.s_coverage is None:
            # Stage 2: coverage unknown. Renormalise over the known terms rather
            # than silently substituting 0, which would be a claim we cannot make.
            denom = beta + gamma
            c.score = round((beta * p + gamma * x) / denom, 4) if denom else 0.0
            c.notes.append("stage-2 score: coverage term not yet measured")
        else:
            c.score = round(alpha * c.s_coverage + beta * p + gamma * x, 4)

    live.sort(key=lambda c: c.score or 0.0, reverse=True)
    return live


def gh_search(query: str, limit: int) -> list[dict]:
    """Fetch candidates via the REST search API.

    Uses `gh api` rather than `gh search repos`: the latter takes qualifiers as
    its own flags and mangles a raw qualifier string into a quoted keyword
    ("Invalid search query"), and its --json field names differ from REST.
    `gh api search/repositories` accepts the full qualifier query verbatim and
    returns the REST shape that Candidate.from_api already maps.
    """
    per_page = min(100, limit)
    items: list[dict] = []
    page = 1
    while len(items) < limit:
        endpoint = (
            f"search/repositories?q={query}"
            f"&per_page={per_page}&page={page}&sort=stars&order=desc"
        )
        out = subprocess.run(
            ["gh", "api", "-X", "GET", endpoint],
            capture_output=True, check=True,
            # Explicit UTF-8: gh emits UTF-8, but text=True on Windows decodes
            # with the ANSI codepage (cp1252) and dies on the first emoji in a
            # repo description.
            encoding="utf-8", errors="replace",
        ).stdout
        batch = json.loads(out).get("items", [])
        if not batch:
            break
        items.extend(batch)
        page += 1
    return items[:limit]


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--candidates", type=Path, help="JSON list of repo objects")
    src.add_argument("--search", help="gh search repos query")
    ap.add_argument("--search-limit", type=int, default=200)
    ap.add_argument("--target", type=int, default=25, help="target corpus size")
    ap.add_argument("--oversample", type=float, default=4.0,
                    help="keep target*oversample for stage 3 (default 4x)")
    ap.add_argument("--alpha", type=float, default=0.5, help="coverage weight")
    ap.add_argument("--beta", type=float, default=0.25, help="popularity weight")
    ap.add_argument("--gamma", type=float, default=0.25, help="complexity weight")
    ap.add_argument("--stale-days", type=int, default=365 * 2)
    ap.add_argument("--monotone-complexity", action="store_true",
                    help="reward size monotonically instead of targeting the median")
    ap.add_argument("--out", type=Path, default=HERE / "corpus_manifest.json")
    a = ap.parse_args()

    total = a.alpha + a.beta + a.gamma
    if abs(total - 1.0) > 1e-9:
        ap.error(f"alpha+beta+gamma must sum to 1, got {total:g}. The weights are "
                 "only interpretable as proportions.")

    raw = gh_search(a.search, a.search_limit) if a.search else json.loads(
        a.candidates.read_text(encoding="utf-8"))
    cands = [Candidate.from_api(d) for d in raw]
    for c in cands:
        apply_gates(c, stale_days=a.stale_days)

    ranked = score(cands, alpha=a.alpha, beta=a.beta, gamma=a.gamma,
                   target_band=not a.monotone_complexity)
    keep_n = int(a.target * a.oversample)
    keep = ranked[:keep_n]

    dropped = [c for c in cands if c.dropped]
    reasons: dict[str, int] = {}
    for c in dropped:
        key = (c.dropped or "").split(" ")[0]
        reasons[key] = reasons.get(key, 0) + 1

    manifest = {
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "weights": {"alpha": a.alpha, "beta": a.beta, "gamma": a.gamma},
        "stage": 2,
        "stage_2_caveat": (
            "Coverage (alpha) is NOT measured here -- it needs a SIM run per repo. "
            "Scores are renormalised over popularity and complexity only, and the "
            "ranking WILL reorder once coverage is known. That is why this keeps "
            f"{a.oversample}x the target."
        ),
        "complexity_mode": "monotone" if a.monotone_complexity else "target-band",
        "target_corpus": a.target,
        "candidates_in": len(cands),
        "passed_gates": len(ranked),
        "kept_for_stage_3": len(keep),
        "drop_reasons": reasons,
        "gates": {
            "min_stars": MIN_STARS, "min_size_kb": MIN_SLOC_KB,
            "max_size_kb": MAX_SLOC_KB, "stale_days": a.stale_days,
        },
        "kept": [asdict(c) for c in keep],
        "dropped": [{"full_name": c.full_name, "reason": c.dropped} for c in dropped],
    }
    a.out.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    print(f"candidates    {len(cands)}")
    print(f"passed gates  {len(ranked)}")
    for k, v in sorted(reasons.items(), key=lambda kv: -kv[1]):
        print(f"  dropped {v:>4}  {k}")
    print(f"kept          {len(keep)} (target {a.target} x {a.oversample})")
    print(f"manifest      {a.out}")
    if keep:
        print(f"\n{'repo':44} {'score':>6} {'pop':>6} {'cplx':>6} {'stars':>7}")
        for c in keep[:15]:
            print(f"{c.full_name[:44]:44} {c.score:>6.3f} {c.s_popularity:>6.3f} "
                  f"{c.s_complexity:>6.3f} {c.stars:>7}")
        print("\nNOTE: pin a SHA per repo before running SIM. Default branches "
              "move -- SIM's own reference run shifted 5460f46 -> dae7ef6 in "
              "three weeks.")


if __name__ == "__main__":
    sys.exit(main())
