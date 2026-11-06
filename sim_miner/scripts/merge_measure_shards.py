"""Join measure runs made in parallel shards into the canonical interim tables.

Run 1 measured the 188 candidates in three processes, each over a disjoint
third of candidates.jsonl with its own output files, because one process
would have taken most of a day. This concatenates each table shard by shard,
so every repository's rows stay together, which `sim hits` and `sim profile`
rely on, and merges the manifests. It refuses to write if a repository
appears in two shards or has a repo row in none.

    python -m sim_miner.scripts.merge_measure_shards data/interim/run1-shards/s*

A folder with no repos.jsonl of its own is read as a folder of shards, one per
subdirectory in name order: the corpus has 2,000, and their paths together run
past what Windows allows on one command line.

    python -m sim_miner.scripts.merge_measure_shards data/interim/corpus-measure/r
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .. import paths

TABLES = {
    "files.jsonl": paths.FILES,
    "repo_commits.jsonl": paths.REPO_COMMITS,
    "file_removals.jsonl": paths.FILE_REMOVALS,
    "repos.jsonl": paths.REPOS,
    "merged_commits.jsonl": paths.MERGED_COMMITS,
}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("shards", nargs="+")
    args = ap.parse_args(argv)
    shards = []
    for s in map(Path, args.shards):
        shards += [s] if (s / "repos.jsonl").exists() else sorted(
            d for d in s.iterdir() if d.is_dir())

    owner: dict[str, Path] = {}
    for s in shards:
        for line in (s / "repos.jsonl").read_text(encoding="utf-8").splitlines():
            if line.strip():
                name = json.loads(line)["full_name"]
                if name in owner:
                    sys.exit("%s is in both %s and %s" % (name, owner[name], s))
                owner[name] = s

    for table, dest in TABLES.items():
        n = 0
        with dest.open("w", encoding="utf-8") as out:
            for s in shards:
                with (s / table).open(encoding="utf-8") as src:
                    for line in src:
                        if line.strip():
                            if json.loads(line)["full_name"] not in owner:
                                sys.exit("%s/%s has rows for a repo with no repo row" % (s, table))
                            out.write(line)
                            n += 1
        print("  %-22s %8d rows" % (table, n))

    done = []
    for s in shards:
        m = json.loads((s / "files.manifest.json").read_text(encoding="utf-8"))
        done += m["repos_done"]
    paths.FILES.with_suffix(".manifest.json").write_text(json.dumps({
        "corpus": str(paths.CANDIDATES), "shards": [str(s) for s in shards],
        "repos": sum(1 for _ in owner), "file_rows": sum(d.get("file_rows", 0) for d in done),
        "repos_done": done}, indent=1) + "\n", encoding="utf-8")
    failed = [d["full_name"] for d in done if "error" in d]
    print("  %d repositories measured, %d failed%s" % (
        len(owner), len(failed), (": " + ", ".join(failed)) if failed else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
