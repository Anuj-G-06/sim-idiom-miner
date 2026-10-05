"""Layer 1 entry point: parameters in, target repositories out.

    python -m miner.run --target 50 --out corpus.jsonl

Stages, cheapest first (criterion-v1.yaml):

    1 frame    one search per star band, snapshot date recorded
    2 gates    twelve pass/fail checks, ~2 API calls per candidate
    3 rank     five equally-weighted percentile terms, no clone needed
    4 cut      top N

Every default below comes from criterion-v1.yaml and every one is overridable on
the command line, so a different question does not need a different script.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

from .gates import DEFAULTS, apply_gates
from .funnel import Funnel
from .github import search_repos, to_candidate
from .score import RepoMetrics, score_repos

HERE = Path(__file__).resolve().parent.parent

# Sampling the frame in star bands rather than taking the top N by stars: GitHub
# caps any single query at 1,000 results, and "top N" would make the corpus even
# more popularity-skewed than the gate already does.
DEFAULT_BANDS = ["500..999", "1000..2499", "2500..9999", ">=10000"]


def build_argparser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="miner.run", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--target", type=int, default=50, help="corpus size (default: 50)")
    p.add_argument("--per-band", type=int, default=60,
                   help="candidates sampled per star band (default: 60)")
    p.add_argument("--bands", nargs="+", default=DEFAULT_BANDS,
                   help="star bands to sample; default %(default)s")
    p.add_argument("--language", default="Python")
    p.add_argument("--stars-min", type=int, default=DEFAULTS["stars_min"])
    p.add_argument("--py-files-min", type=int, default=DEFAULTS["py_files_min"])
    p.add_argument("--committers-min", type=int, default=DEFAULTS["committers_min"])
    p.add_argument("--no-packaging-manifest", action="store_true",
                   help="drop the 'is an installable package' gate")
    p.add_argument("--out", default="corpus.jsonl")
    p.add_argument("--funnel-out", default="funnel.json")
    p.add_argument("--limit-candidates", type=int, default=0,
                   help="stop after N candidates (for a smoke test)")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_argparser().parse_args(argv)
    cfg = dict(DEFAULTS)
    cfg["stars_min"] = args.stars_min
    cfg["py_files_min"] = args.py_files_min
    cfg["committers_min"] = args.committers_min
    if args.no_packaging_manifest:
        cfg["require_packaging_manifest"] = False

    snapshot = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")

    # ---- stage 1: frame -------------------------------------------------
    hits: dict[str, dict] = {}
    queries = []
    for band in args.bands:
        q = "language:%s fork:false stars:%s" % (args.language, band)
        queries.append(q)
        print("  frame  %-46s " % q, end="", flush=True)
        items = search_repos(q, args.per_band)
        for it in items:
            hits.setdefault(it["full_name"], it)
        print("%d" % len(items))
    candidates = list(hits.values())
    if args.limit_candidates:
        candidates = candidates[: args.limit_candidates]
    print("  framed: %d unique candidates" % len(candidates))

    # ---- stage 2: gates -------------------------------------------------
    funnel = Funnel(framed=len(candidates))
    survivors: list[tuple[dict, object]] = []
    for i, item in enumerate(candidates, 1):
        if i % 25 == 0:
            print("    gated %d/%d" % (i, len(candidates)), flush=True)
        cand = to_candidate(item)
        if cand is None:
            funnel.rejected("unreachable", item["full_name"])
            continue
        verdict = apply_gates(cand, cfg)
        if verdict.passed:
            survivors.append((item, cand))
        else:
            funnel.rejected(verdict.failed_gate, item["full_name"])
    funnel.survived(len(survivors))
    print("  survived gates: %d" % len(survivors))

    # ---- stage 3: rank --------------------------------------------------
    metrics = [
        RepoMetrics(
            full_name=item["full_name"],
            stars=item.get("stargazers_count", 0),
            commits_total=cand.committers * 50,   # proxy; see LIMITATIONS below
            committers_total=cand.committers,
            py_files_total=cand.py_files,
            first_commit=dt.date.fromisoformat(item["created_at"][:10]),
            last_commit=dt.date.fromisoformat(item["pushed_at"][:10]),
        )
        for item, cand in survivors
    ]
    ranked = score_repos(metrics)[: args.target]
    chosen = {r.full_name: r for r in ranked}

    # ---- stage 4: emit --------------------------------------------------
    by_name = {item["full_name"]: (item, cand) for item, cand in survivors}
    rows = []
    for r in ranked:
        item, cand = by_name[r.full_name]
        rows.append({
            "repo_url": item["html_url"],
            "full_name": item["full_name"],
            "commit_sha": None,                   # filled at acquire time
            "default_branch": item.get("default_branch"),
            "snapshot_date": snapshot,
            "stars": item.get("stargazers_count", 0),
            "forks": item.get("forks_count", 0),
            "first_commit_date": item["created_at"][:10],
            "last_commit_date": item["pushed_at"][:10],
            "files_per_project": cand.py_files,
            "committers_per_project": cand.committers,
            "license": cand.license_spdx,
            "python_floor": None,                 # stage 4 reads this from the tree
            "rank_total": round(r.total, 4),
            **{"rank_" + k: round(v, 4) for k, v in r.subscores.items()},
            "funnel_stage_admitted": "rank",
        })

    Path(args.out).write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    Path(args.funnel_out).write_text(
        json.dumps({"snapshot_date": snapshot, "queries": queries,
                    "config": {k: v for k, v in cfg.items() if not callable(v)},
                    **funnel.report()}, indent=1, default=list) + "\n",
        encoding="utf-8")

    print("\n  wrote %s (%d repos) and %s" % (args.out, len(rows), args.funnel_out))
    for g, n in funnel.removed_by.most_common():
        print("    -%-28s %d" % (g, n))
    return 0


if __name__ == "__main__":
    sys.exit(main())
