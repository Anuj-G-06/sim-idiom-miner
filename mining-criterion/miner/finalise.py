"""Stages 7-9: deduplicate, rank on the measured columns, cut to N.

    python -m miner.finalise --files files.jsonl --target 50

The last three stages of layer 1, in the order that matters:

    filter -> columns -> DEDUP -> RANK -> CUT

Dedup first because a repo padded with vendored copies must not out-rank one
with the same amount of original code. Rank second because only now do columns
exist worth ranking on. Cut last, because a cut taken before either is a
corpus fixed on reputation rather than content.

Writes:
    files.deduped.jsonl   every row, with is_duplicate / duplicate_of marked
    corpus.jsonl          the final N, ranked, with profiles and sub-scores
    dedup-report.json     counts and the rate, published rather than applied
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .dedup import dedup_file_rows
from .rank_final import rank_repos


def load_rows(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="miner.finalise", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--files", default="files.jsonl")
    ap.add_argument("--target", type=int, default=50, help="corpus size (default: 50)")
    ap.add_argument("--out", default="corpus.jsonl")
    ap.add_argument("--files-out", default="files.deduped.jsonl")
    ap.add_argument("--report-out", default="dedup-report.json")
    ap.add_argument("--content-from", default="",
                    help="optional dir of checkouts, to re-read text for near-dup")
    args = ap.parse_args(argv)

    rows = load_rows(Path(args.files))
    print("  loaded %d file rows" % len(rows))

    # ---- stage 7: dedup -------------------------------------------------
    # files.jsonl carries content_sha256 but not content, so exact dedup works
    # directly and near-duplicate detection needs the text. Where it is absent
    # we run exact only, and say so in the report rather than reporting a near
    # rate of zero as though it had been measured.
    # Dedup compares DISTINCT FILES, not table rows. files.jsonl is one row
    # per (file, commit), so comparing rows would score a file against its own
    # history -- an artifact of the grain, which would then penalise exactly
    # the long-lived repositories a temporal study wants.
    report = dedup_file_rows(rows)
    report["near_duplicate_detection"] = (
        "SKIPPED - files.jsonl stores hashes, not text. Exact dedup only; the "
        "near-duplicate rate is unmeasured, NOT zero.")
    print("  dedup: %d files -> %d distinct (%d duplicates, %.1f%%) across %d rows"
          % (report["files"], report["distinct_files"],
             report["exact_duplicate_files"], report["duplicate_rate"] * 100,
             report["rows"]))

    # ---- stage 8: rank --------------------------------------------------
    ranked = rank_repos(rows)
    print("  ranked %d repos on %d measured terms" % (len(ranked), 5))

    # ---- stage 9: cut ---------------------------------------------------
    chosen = ranked[: args.target]
    print("  cut to %d" % len(chosen))

    Path(args.files_out).write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    Path(args.report_out).write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    Path(args.out).write_text("\n".join(json.dumps({
        "full_name": r.full_name,
        "repo_url": "https://github.com/" + r.full_name,
        "rank_total": round(r.total, 4),
        **{"rank_" + k: round(v, 4) for k, v in r.subscores.items()},
        **r.profile,
    }) for r in chosen) + "\n", encoding="utf-8")

    print("\n  wrote %s (%d repos), %s, %s"
          % (args.out, len(chosen), args.files_out, args.report_out))
    print("\n  %-3s %-34s %-7s %-8s %-8s %s"
          % ("#", "repo", "total", "sloc", "files", "dup rate"))
    for i, r in enumerate(chosen[:15], 1):
        p = r.profile
        print("  %-3d %-34s %-7.3f %-8d %-8d %.1f%%"
              % (i, r.full_name[:34], r.total, p["sloc_distinct"],
                 p["distinct_files"], p["duplicate_rate"] * 100))
    return 0


if __name__ == "__main__":
    sys.exit(main())
