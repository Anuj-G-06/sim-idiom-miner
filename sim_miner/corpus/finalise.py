"""Stages 5-6: rank on the measured columns, then cut to N.

    python -m miner.finalise --files files.jsonl --target 50

The last two stages of layer 1, in the order that matters:

    filter -> columns -> RANK -> CUT

Rank only once the columns exist; cut last. A cut taken earlier fixes the
corpus on reputation -- stars and a file count -- rather than on content.

Deduplication is deliberately NOT here. Judging two files "the same" needs
AST-level comparison, which belongs to the matching layer; layer 1 emits
`content_sha256` per file and leaves the judgement downstream.

Writes:
    corpus.jsonl   the final N, ranked, with profiles and sub-scores
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# The repo-wide data tree; see sim_miner/paths.py.
_D = Path(__file__).resolve().parents[2] / "data"

from .pepfilter import select_for_peps
from .peps import required_floor
from .rank_final import (FINAL_TERMS, MAX_PARSE_FAILURE_RATE,
                         exclude_unparseable, rank_repos)
from .version import pack_or_none


def load_rows(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="sim_miner.corpus.finalise", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--files", default=str(_D / "interim" / "files.jsonl"))
    ap.add_argument("--repos", default=str(_D / "interim" / "repos.jsonl"),
                    help="the repo table, for the floor the PEP filter reads")
    ap.add_argument("--peps", type=int, nargs="*", default=[],
                    help="select the corpus FOR these PEPs: drop repos whose "
                         "declared floor never reaches the version they need. "
                         "Default: no filter, every gated repo survives.")
    ap.add_argument("--target", type=int, default=50, help="corpus size (default: 50)")
    ap.add_argument("--max-parse-failure", type=float, default=MAX_PARSE_FAILURE_RATE,
                    help="drop repos above this unparseable share (default: %.2f)"
                         % MAX_PARSE_FAILURE_RATE)
    ap.add_argument("--out", default=str(_D / "processed" / "corpus.jsonl"))
    args = ap.parse_args(argv)

    rows = load_rows(Path(args.files))
    print("  loaded %d file rows" % len(rows))

    # ---- optional: select FOR the question ------------------------------
    # A denominator filter. It asks whether these idioms ever had a chance
    # to appear in this repo, never whether they did.
    if args.peps:
        repo_rows = load_rows(Path(args.repos))
        need = required_floor(args.peps)
        key = pack_or_none(need)
        kept, dropped = select_for_peps(repo_rows, key)
        print("  PEP filter %s -> needs Python %s"
              % (args.peps, ("%d.%d" % need) if need else "(none versioned)"))
        if dropped:
            print("    dropped %d of %d repos:" % (len(dropped), len(repo_rows)))
            for n, why in sorted(dropped.items(), key=lambda kv: kv[1]):
                print("      %-40s %s" % (n[:40], why))
        keep = {r["full_name"] for r in kept}
        before = len(rows)
        rows = [r for r in rows if r["full_name"] in keep]
        print("    %d -> %d file rows" % (before, len(rows)))
        if not rows:
            print("\n  NOTHING SURVIVES. No repo in this corpus ever declared "
                  "a floor these PEPs need, so the corpus cannot answer the "
                  "question -- which is a finding, not an empty result.")
            return 1

    # ---- guard: repos that will not parse -------------------------------
    # Reported, never silent. See rank_final.exclude_unparseable for why this
    # is a threshold and not the ranking term it used to be.
    rows, unparseable = exclude_unparseable(rows, args.max_parse_failure)
    if unparseable:
        print("  dropped %d repo(s) over %.0f%% unparseable:"
              % (len(unparseable), args.max_parse_failure * 100))
        for n, rate in sorted(unparseable.items(), key=lambda kv: -kv[1]):
            print("    %-40s %.1f%%" % (n, rate * 100))
    else:
        print("  parse guard: no repo over %.0f%% unparseable"
              % (args.max_parse_failure * 100))

    # ---- stage 5: rank --------------------------------------------------
    ranked = rank_repos(rows)
    print("  ranked %d repos on %d measured terms" % (len(ranked), len(FINAL_TERMS)))

    # ---- stage 6: cut ---------------------------------------------------
    chosen = ranked[: args.target]
    print("  cut to %d" % len(chosen))

    Path(args.out).write_text("\n".join(json.dumps({
        "full_name": r.full_name,
        "repo_url": "https://github.com/" + r.full_name,
        "rank_total": round(r.total, 4),
        **{"rank_" + k: round(v, 4) for k, v in r.subscores.items()},
        **r.profile,
    }) for r in chosen) + "\n", encoding="utf-8")

    print("\n  wrote %s (%d repos)" % (args.out, len(chosen)))
    print("\n  %-3s %-34s %-7s %-8s %-8s %s"
          % ("#", "repo", "total", "sloc", "files", "rows"))
    for i, r in enumerate(chosen[:15], 1):
        p = r.profile
        print("  %-3d %-34s %-7.3f %-8d %-8d %d"
              % (i, r.full_name[:34], r.total, p["sloc_total"],
                 p["files"], p["commit_rows"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
