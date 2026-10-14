"""JSONL -> CSV, so the tables can be opened in a spreadsheet.

    python -m miner.export                      # both tables
    python -m miner.export repos.jsonl          # just one
    python -m miner.export --out-dir csv/

JSONL is the right wire format: streamable, one self-describing record per
line, no header to drift out of sync with the rows. It is the wrong format
for looking at. CSV is the reverse on both counts, so the pipeline writes
JSONL and this converts on demand.

Two columns are not scalars and have to be flattened in a way that stays
readable, rather than dumping JSON into a cell:

    floor_chain      [{version: "3.6", ...}, ...]  ->  "3.6 > 3.10"
    future_imports   ["annotations"]               ->  "annotations"

That loses the per-period dates, sources and confidences. The CSV is for
reading; `repos.jsonl` remains the record.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

# The repo-wide data tree; see sim_miner/paths.py.
_D = Path(__file__).resolve().parents[2] / "data"

DEFAULT_TABLES = (
    "repos.jsonl",
    "repo_commits.jsonl",
    "files.jsonl",
    "corpus.jsonl",
    "candidates.jsonl",
)


def flatten(column: str, value):
    """One JSON value -> one cell."""
    if value is None:
        return ""  # "None" in a cell reads as a 4-char string
    if isinstance(value, list):
        if not value:
            return ""
        if column == "floor_chain":
            # The step function, readable. Dates and provenance stay in the
            # JSONL; a cell that holds all of it is a cell nobody reads.
            return " > ".join(str(p.get("version")) for p in value)
        return ", ".join(str(v) for v in value)
    if isinstance(value, dict):
        return json.dumps(value, separators=(",", ":"))
    return value


def to_csv(rows: list[dict], out) -> int:
    """Write rows as CSV. Header is the union of keys, in first-seen order."""
    header: list[str] = []
    seen = set()
    for r in rows:
        for k in r:
            if k not in seen:
                seen.add(k)
                header.append(k)
    w = csv.DictWriter(
        out, fieldnames=header, lineterminator="\n", extrasaction="ignore"
    )
    w.writeheader()
    for r in rows:
        w.writerow({k: flatten(k, r.get(k)) for k in header})
    return len(rows)


def convert(src: Path, dest: Path) -> int:
    rows = [
        json.loads(l) for l in src.read_text(encoding="utf-8").splitlines() if l.strip()
    ]
    if not rows:
        return 0
    # utf-8-sig: Excel on Windows reads a plain UTF-8 CSV as the system
    # codepage and mangles any non-ASCII path or author name.
    with dest.open("w", encoding="utf-8-sig", newline="") as fh:
        return to_csv(rows, fh)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="sim_miner.corpus.export",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument(
        "tables",
        nargs="*",
        default=list(DEFAULT_TABLES),
        help="jsonl files to convert (default: all four)",
    )
    ap.add_argument(
        "--out-dir",
        default=str(_D / "processed"),
        help="where to write (default: data/processed/)",
    )
    args = ap.parse_args(argv)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name in args.tables:
        src = Path(name)
        if not src.exists():
            print("  %-22s missing, skipped" % name)
            continue
        dest = out_dir / (src.stem + ".csv")
        n = convert(src, dest)
        print("  %-22s -> %-28s %6d rows  %s" % (name, str(dest), n, _size(dest)))
    return 0


def _size(p: Path) -> str:
    b = p.stat().st_size
    return (
        "%d B" % b
        if b < 1024
        else ("%.0f KB" % (b / 1024) if b < 1048576 else "%.1f MB" % (b / 1048576))
    )


if __name__ == "__main__":
    sys.exit(main())
