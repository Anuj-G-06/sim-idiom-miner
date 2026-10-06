"""Stage 5 — the real ranking, over the file table.

The order matters and is the point:

    filter -> columns -> RANK -> cut

The prefilter in stage 2 only gated. It never ranked, because before the files
are measured the only available numbers are what the API happened to know —
stars, a file count — which describe a repository's reputation rather than its
code. Ranking on those and cutting to N would fix the corpus before a single
real metric existed.

These terms are measured from the code itself, and every one is still
denominator-safe: none can see whether an idiom is present.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from .score import percentile_rank, target_band

FINAL_TERMS = ("volume", "density", "documentation")


# Above this share of unparseable files a repository is not really Python 3,
# and every AST count taken from it is measuring the fraction that happened to
# parse. It is a GUARD, not a ranking term: on the 5 Oct 2026 sample the worst
# repo sat at 0.0185, so it fires rarely by design. The threshold is stated
# rather than tuned, and is unvalidated -- no labelled set exists for it.
MAX_PARSE_FAILURE_RATE = 0.10


def exclude_unparseable(file_rows: list[dict],
                        max_rate: float = MAX_PARSE_FAILURE_RATE
                        ) -> tuple[list[dict], dict[str, float]]:
    """Drop repos whose files mostly will not parse. Returns (kept, dropped).

    Parse health used to be a ranking term, `1 - parse_failure_rate`. It was
    removed because it ranked nothing: nearly every modern repo parses, so
    nearly every repo tied at the same percentile and the term contributed a
    constant -- diluting the terms that do discriminate while measuring
    nothing. The underlying fact still matters, so it is applied here, where a
    threshold belongs, and reported rather than applied silently.
    """
    profiles = repo_profiles(file_rows)
    dropped = {n: p["parse_failure_rate"] for n, p in profiles.items()
               if p["parse_failure_rate"] > max_rate}
    kept = [r for r in file_rows if r["full_name"] not in dropped]
    return kept, dropped


@dataclass(frozen=True)
class RankedRepo:
    full_name: str
    total: float
    subscores: dict[str, float] = field(default_factory=dict)
    profile: dict = field(default_factory=dict)


def repo_profiles(file_rows: list[dict]) -> dict[str, dict]:
    """Aggregate file rows into one profile per repository.

    Deduplication is NOT done here. Deciding that two files are "the same"
    needs AST-level comparison -- renaming every identifier leaves no shared
    token, so text methods score a clone at zero similarity -- and that is the
    matching layer's job. Layer 1 emits `content_sha256` per file and lets
    matching decide equivalence.

    Path-based exclusions stay, because `is_vendored` and `is_generated` are
    facts about where a file sits, not judgements about what it means.
    """
    agg: dict[str, dict] = defaultdict(lambda: {
        "files": 0, "sloc_total": 0, "sloc_original": 0,
        "comment_lines": 0, "ast_nodes": 0, "parse_failures": 0,
        "test_files": 0, "excluded_files": 0, "commit_rows": 0,
    })

    # One row per (file, commit): collapse to one entry per file first.
    # Summing over rows would multiply a repo's size by its commit depth, so
    # the longest-lived repositories -- the ones a temporal study most wants --
    # would score highest for entirely the wrong reason.
    per_file: dict[tuple[str, str], dict] = {}
    rows_per_repo: dict[str, int] = defaultdict(int)
    for r in file_rows:
        rows_per_repo[r["full_name"]] += 1
        key = (r["full_name"], r.get("file_path", ""))
        if key not in per_file:
            per_file[key] = r

    for (name, _path), r in per_file.items():
        a = agg[name]
        a["files"] += 1
        a["sloc_total"] += r.get("sloc", 0)
        a["comment_lines"] += r.get("comment_lines", 0)
        a["ast_nodes"] += r.get("ast_nodes", 0)
        if not r.get("parses", True):
            a["parse_failures"] += 1
        if r.get("is_test"):
            a["test_files"] += 1
        # Vendored and generated code is real code, and it is counted in the
        # totals -- but it is not THIS repository's work, so it is not what
        # the repository is ranked on.
        if r.get("is_vendored") or r.get("is_generated"):
            a["excluded_files"] += 1
        else:
            a["sloc_original"] += r.get("sloc", 0)
    for name, n in rows_per_repo.items():
        agg[name]["commit_rows"] = n

    for a in agg.values():
        n = max(a["files"], 1)
        a["parse_failure_rate"] = round(a["parse_failures"] / n, 4)
        a["comment_ratio"] = round(
            a["comment_lines"] / max(a["sloc_total"] + a["comment_lines"], 1), 4)
        a["ast_per_sloc"] = round(a["ast_nodes"] / max(a["sloc_total"], 1), 3)
    return dict(agg)


def rank_repos(file_rows: list[dict]) -> list[RankedRepo]:
    """Three equally-weighted percentile terms over the measured profiles."""
    profiles = repo_profiles(file_rows)
    if not profiles:
        return []
    names = sorted(profiles)

    raw = {
        # how much original code there is to find idioms in
        "volume": [profiles[n]["sloc_original"] for n in names],
        # structure per line: dense code has more to detect than config-like code
        "density": [profiles[n]["ast_per_sloc"] for n in names],
        # commented code signals maintenance; the band avoids rewarding
        # docstring-only files at one end or uncommented dumps at the other
        "documentation": [profiles[n]["comment_ratio"] for n in names],
    }
    pct = {k: percentile_rank(v) for k, v in raw.items()}
    pct["documentation"] = [target_band(p) for p in pct["documentation"]]

    out = []
    for i, n in enumerate(names):
        subs = {t: pct[t][i] for t in FINAL_TERMS}
        out.append(RankedRepo(n, sum(subs.values()) / len(FINAL_TERMS),
                              subs, profiles[n]))
    return sorted(out, key=lambda r: (-r.total, r.full_name))
