"""Stages 7-8: rank on the measured columns, then cut to N.

    python -m miner.finalise --files files.jsonl --target 50

The last three stages of layer 1, in the order that matters:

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

from .rank_final import rank_repos


def load_rows(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="miner.finalise", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--files", default="files.jsonl")
    ap.add_argument("--target", type=int, default=50, help="corpus size (default: 50)")
    ap.add_argument("--out", default="corpus.jsonl")
    args = ap.parse_args(argv)

    rows = load_rows(Path(args.files))
    print("  loaded %d file rows" % len(rows))

    # ---- stage 7: rank --------------------------------------------------
    ranked = rank_repos(rows)
    print("  ranked %d repos on %d measured terms" % (len(ranked), 4))

    # ---- stage 8: cut ---------------------------------------------------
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
