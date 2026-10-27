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
import random
import sys
from pathlib import Path

# The repo-wide data tree; see sim_miner/paths.py.
_D = Path(__file__).resolve().parents[2] / "data"

from ..runconfig import load_config
from .gates import apply_gates, gate_config
from .funnel import Funnel
from .github import count_repos, search_page, search_repos, to_candidate
from .sampling import CAP, band_expr, choose_pages, parse_band, split_band

HERE = Path(__file__).resolve().parent.parent

# Star bands exist because GitHub caps any single query at 1,000 results. The
# bands alone are not enough: every one of them holds more than 1,000 Python
# repositories, so a banded query still returns the band's ceiling. Spreading
# the draw across each band is `_spread_over_band`, gated on frame.sample.
DEFAULT_BANDS = ["500..999", "1000..2499", "2500..9999", ">=10000"]


def _spread_over_band(band: str, args, seed: int) -> list[dict]:
    """Sample across a whole star band instead of skimming its top.

    One query cannot do it: GitHub caps a search at 1,000 results and the
    500-999 band holds over 11,000 Python repositories, so `sort=stars` plus
    "take the first N" returns the band's ceiling every time. The band is
    split into sub-ranges small enough to be seen whole, pages are drawn
    across them in proportion to how many repositories each holds, and the
    pooled result is sampled down to `--per-band`.

    See sim_miner/corpus/sampling.py for the two pure functions this drives.
    """
    lo, hi = parse_band(band)
    q_of = lambda a, b: "language:%s fork:false stars:%s" % (  # noqa: E731
        args.language, band_expr(a, b))
    pieces = split_band(lo, hi, lambda a, b: count_repos(q_of(a, b)))
    over = sum(1 for _, _, n in pieces if n >= CAP)
    print("[%d pieces%s] " % (len(pieces), ", %d over cap" % over if over else ""),
          end="", flush=True)

    pool: list[dict] = []
    for idx, page in choose_pages(pieces, args.per_band, seed):
        p_lo, p_hi, _ = pieces[idx]
        pool.extend(search_page(q_of(p_lo, p_hi), page))

    uniq = list({it["full_name"]: it for it in pool}.values())
    rng = random.Random("%s:%s" % (seed, band))
    return rng.sample(uniq, min(args.per_band, len(uniq)))


def build_argparser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="sim_miner.corpus.frame",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument(
        "--per-band",
        type=int,
        default=60,
        help="candidates sampled per star band (default: 60)",
    )
    p.add_argument(
        "--bands",
        nargs="+",
        default=DEFAULT_BANDS,
        help="star bands to sample; default %(default)s",
    )
    p.add_argument("--language", default="Python")
    # Defaults live in config.yaml. These override it for one run; None
    # means "no opinion", so the file's value stands.
    p.add_argument("--config", default=None, help="path to a run config")
    p.add_argument("--py-files-min", type=int, default=None)
    p.add_argument("--committers-min", type=int, default=None)
    p.add_argument(
        "--no-packaging-manifest",
        action="store_true",
        help="drop the 'is an installable package' gate",
    )
    p.add_argument("--out", default=str(_D / "raw" / "candidates.jsonl"))
    p.add_argument("--funnel-out", default=str(_D / "raw" / "funnel.json"))
    p.add_argument(
        "--limit-candidates",
        type=int,
        default=0,
        help="stop after N candidates (for a smoke test)",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_argparser().parse_args(argv)
    run = load_config(args.config)
    over = {}
    if args.py_files_min is not None:
        over["min_py_files"] = args.py_files_min
    if args.committers_min is not None:
        over["min_committers"] = args.committers_min
    if args.no_packaging_manifest:
        over["require_packaging_manifest"] = False
    cfg = gate_config({"gates": dict(run["gates"], **over)})

    snapshot = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")

    # ---- stage 1: frame -------------------------------------------------
    hits: dict[str, dict] = {}
    queries = []
    seed = run["frame"].get("seed") or 0
    spread = run["frame"].get("sample") == "random"
    for band in args.bands:
        q = "language:%s fork:false stars:%s" % (args.language, band)
        queries.append(q)
        print("  frame  %-46s " % q, end="", flush=True)
        if not spread:
            # `sample: top`: the old behaviour, kept so a published corpus can
            # still be reproduced by naming the config that produced it.
            items = search_repos(q, args.per_band)
        else:
            items = _spread_over_band(band, args, seed)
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

    # ---- emit every survivor (NOT a stage: no decision is taken) -------------------------------
    # NO ranking and NO cut here. Until stage 4 has run there are no columns
    # worth ranking on: stars and file counts are what the API happened to
    # know, not what the code is. Ranking on them and cutting to N would fix
    # the corpus before a single real metric existed.
    #
    #   filter -> columns -> rank -> cut
    #
    # So this stage writes ALL gated survivors. miner.build_files clones them,
    # miner.build_files measures the columns, miner.rank_final ranks on the
    # columns, and the cut happens there.
    rows = []
    for item, cand in survivors:
        rows.append(
            {
                "repo_url": item["html_url"],
                "full_name": item["full_name"],
                "commit_sha": None,  # pinned at acquire time
                "default_branch": item.get("default_branch"),
                "snapshot_date": snapshot,
                "stars": item.get("stargazers_count", 0),
                "forks": item.get("forks_count", 0),
                "first_commit_date": item["created_at"][:10],
                "last_commit_date": item["pushed_at"][:10],
                "files_per_project": cand.py_files,
                "committers_per_project": cand.committers,
                "license": cand.license_spdx,
                "funnel_stage_admitted": "gates",
            }
        )

    Path(args.out).write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8"
    )
    Path(args.funnel_out).write_text(
        json.dumps(
            {
                "snapshot_date": snapshot,
                "queries": queries,
                "config": {k: v for k, v in cfg.items() if not callable(v)},
                **funnel.report(),
            },
            indent=1,
            default=list,
        )
        + "\n",
        encoding="utf-8",
    )

    print("\n  wrote %s (%d repos) and %s" % (args.out, len(rows), args.funnel_out))
    for g, n in funnel.removed_by.most_common():
        print("    -%-28s %d" % (g, n))
    return 0


if __name__ == "__main__":
    sys.exit(main())
