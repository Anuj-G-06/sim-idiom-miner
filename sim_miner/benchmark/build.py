"""Build the benchmark: layer 1's tables + the rules -> benchmark.jsonl.

    python -m sim_miner.benchmark.build --peps 484 526 589 604 702
    python -m sim_miner.benchmark.build --csv          # also a spreadsheet view

One pass. Detection and matching are a single stage -- the rules carry
`side: modern | legacy`, so what pairs is decided by the same files that
decide what is found -- and running them together means no intermediate
file to keep in sync. `--instances-out` still writes the detection-only
table for anyone who wants it.

This module is the only part that knows layer 1 exists. `detect` and
`annotate` take plain values and could be fed by anything.

A row is a REFERENCE -- repo, commit, path, line span -- never a copy of
the source. The clones are already on disk and the rest is one join away:

    (full_name, commit_sha, file_path) -> files.jsonl
    (full_name, commit_sha)            -> repo_commits.jsonl
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

from .. import paths
from .annotate import annotate
from .detect import detect, load_rules

SCHEMA_VERSION = 1

INSTANCE_COLUMNS = (
    # a stable, deterministic key so two runs can be compared row by row
    "instance_id",
    # WHERE: the join key into layer 1, plus the span within the file
    "full_name", "commit_sha", "file_path",
    "line_start", "line_end", "col_start", "col_end",
    # WHAT: what was found there
    "pep", "idiom_id", "side", "rule_id",
    "schema_version",
)

GITHUB = "https://github.com/%s/blob/%s/%s#L%s-L%s"


# ----------------------------------------------------------------- content
def read_repo_content(repo_dir: Path, pairs: list[tuple[str, str]]) -> dict:
    """Layer 1's blob reader, imported here and nowhere else."""
    sys.path.insert(0, str(paths.REPO / "sim_miner"))
    from sim_miner.corpus.content import read_many                            # noqa: PLC0415
    if not (repo_dir / ".git").exists():
        return {}
    return read_many(repo_dir, pairs)


def slice_lines(text: str, line_start: int, line_end: int) -> str:
    """Lines line_start..line_end, 1-INDEXED and INCLUSIVE.

    Out of range clamps rather than raising: a span past the end means the
    reference and the content have drifted, which a consumer should see as
    empty, not as a crash.
    """
    return "\n".join(text.splitlines()[max(line_start, 1) - 1:line_end])


def resolve(rows: list[dict], cache: Path) -> dict[int, str]:
    """Source for each row, by index. Batched one git process per repo."""
    by_repo: dict[str, list[int]] = defaultdict(list)
    for i, r in enumerate(rows):
        by_repo[r["full_name"]].append(i)
    out: dict[int, str] = {}
    for full_name, idxs in by_repo.items():
        blobs = read_repo_content(
            cache / full_name.replace("/", "__"),
            [(rows[i]["commit_sha"], rows[i]["file_path"]) for i in idxs])
        for i in idxs:
            text = blobs.get((rows[i]["commit_sha"], rows[i]["file_path"]))
            if text is not None:
                out[i] = slice_lines(text, rows[i]["line_start"], rows[i]["line_end"])
    return out


# --------------------------------------------------------------- detection
def build(file_rows: list[dict], rules, cache: Path) -> list[dict]:
    by_repo: dict[str, list[dict]] = defaultdict(list)
    for r in file_rows:
        by_repo[r["full_name"]].append(r)

    out: list[dict] = []
    for full_name, rows in by_repo.items():
        blobs = read_repo_content(
            cache / full_name.replace("/", "__"),
            [(r["commit_sha"], r["file_path"]) for r in rows])
        for r in rows:
            text = blobs.get((r["commit_sha"], r["file_path"]))
            if text is None:
                continue
            for m in detect(text, rules):
                out.append({
                    "instance_id": paths.instance_id(
                        full_name, r["commit_sha"], r["file_path"],
                        m.line_start, m.col_start, m.idiom_id),
                    "full_name": full_name,
                    "commit_sha": r["commit_sha"],
                    "file_path": r["file_path"],
                    "line_start": m.line_start, "line_end": m.line_end,
                    "col_start": m.col_start, "col_end": m.col_end,
                    "pep": m.pep, "idiom_id": m.idiom_id,
                    "side": m.side, "rule_id": m.rule_id,
                    "schema_version": SCHEMA_VERSION,
                })
    return out


# ------------------------------------------------------------------ output
def permalink(repo, sha, path, start, end) -> str:
    return GITHUB % (repo, sha, path, start, end or start) if (repo and sha and path) else ""


def to_csv(rows: list[dict], dest: Path, limit: int = 0) -> int:
    """A spreadsheet view, with the permalink the JSONL deliberately omits.

    Derived, never stored: at 1.4M rows a ~100-character URL would add
    ~146 MB to restate four columns. A CSV is read by a person who should
    not have to assemble a URL to check one row; the JSONL is not.
    """
    flat = []
    for r in (rows[:limit] if limit else rows):
        ni = r.get("non_idiomatic") or {}
        row = {k: v for k, v in r.items() if k != "non_idiomatic"}
        row["permalink"] = permalink(r["full_name"], r["commit_sha"],
                                     r["file_path"], r["line_start"], r["line_end"])
        row["ni_commit"] = ni.get("commit_sha", "")
        row["ni_line_start"] = ni.get("line_start", "")
        row["ni_line_end"] = ni.get("line_end", "")
        # The counterpart's own commit: linking it at the modern sha would
        # show code that had already been replaced.
        row["ni_permalink"] = permalink(r["full_name"], ni.get("commit_sha"),
                                        ni.get("file_path"), ni.get("line_start"),
                                        ni.get("line_end")) if ni else ""
        flat.append(row)
    if not flat:
        return 0
    # utf-8-sig: Excel on Windows reads plain UTF-8 as the system codepage.
    with dest.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(flat[0]), lineterminator="\n",
                           extrasaction="ignore")
        w.writeheader()
        w.writerows(flat)
    return len(flat)


def _load(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def _write(rows: list[dict], dest: Path) -> None:
    dest.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="sim_miner.benchmark.build", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--files", default=str(paths.FILES))
    ap.add_argument("--commits", default=str(paths.REPO_COMMITS))
    ap.add_argument("--rules", default=str(paths.RULES))
    ap.add_argument("--peps", type=int, nargs="*", default=None,
                    help="allowlist; omit for every rule found")
    ap.add_argument("--cache", default=str(paths.CACHE))
    ap.add_argument("--out", default=str(paths.BENCHMARK_ROWS))
    ap.add_argument("--instances-out", default=None,
                    help="also write the detection-only table")
    ap.add_argument("--csv", action="store_true", help="also write a spreadsheet view")
    ap.add_argument("--csv-limit", type=int, default=50000)
    args = ap.parse_args(argv)
    paths.ensure()

    file_rows = _load(Path(args.files))
    rules = load_rules(args.rules, peps=set(args.peps) if args.peps else None)
    print("  %d file rows, %d rules over %d idioms"
          % (len(file_rows), len(rules), len({r.idiom_id for r in rules})))

    instances = build(file_rows, rules, Path(args.cache).resolve())
    print("  detected %d occurrences" % len(instances))
    if args.instances_out:
        _write(instances, Path(args.instances_out))

    rows = annotate(instances, _load(Path(args.commits)))
    _write(rows, Path(args.out))
    paired = sum(1 for r in rows if r["cut"] == "paired")
    print("  wrote %s  %d rows  (%d paired, %d unpaired)"
          % (args.out, len(rows), paired, len(rows) - paired))

    if args.csv:
        dest = Path(args.out).with_suffix(".csv")
        n = to_csv(rows, dest, args.csv_limit)
        print("  wrote %s  %d rows" % (dest, n))

    per = defaultdict(int)
    for r in rows:
        per[(r["pep"], r["idiom_id"], r["side"])] += 1
    for (pep, idiom, side), n in sorted(per.items(), key=lambda kv: -kv[1]):
        print("    PEP %-5s %-24s %-7s %d" % (pep, idiom, side, n))
    return 0


if __name__ == "__main__":
    sys.exit(main())
