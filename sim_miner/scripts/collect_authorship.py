"""Collect who wrote every commit of a manifest's repositories (criterion B6, docs/09).

For each repository in the manifest (the pilot's, or the corpus's of docs/11),
its clone at the pinned commit, reused when it is already on disk, then the raw
rows of every non-merge commit reachable from it (merged_commits.all_commits)
and its first agent config file. No labels are written: authorship.label makes
them where they are used, so the sensitivity date is applied there and nothing
here needs re-running.

    python -m sim_miner.scripts.collect_authorship --manifest FILE --out DIR [--workers 8]

Resumable: a repository whose rows are on disk is skipped. ROOT/r/ holds one
file per repository; the run ends by joining them into ROOT/commits.jsonl and
ROOT/repos.jsonl, and ROOT/errors.jsonl lists any that failed.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .. import paths
from ..corpus.agent_config import config_entries, first_agent_config
from ..corpus.measure import clone, git
from ..corpus.merged_commits import all_commits


def slug(full_name: str) -> str:
    return full_name.replace("/", "__")


def one(row: dict, cache: Path, root: Path, entries: list[str]) -> tuple[str, int, float]:
    """Clone, walk and write one repository; (name, commits, minutes)."""
    name, t0 = row["full_name"], time.time()
    dest = cache / slug(name)
    sha = clone(name, dest, row.get("commit_sha"))
    rows = all_commits(dest, name, git)
    repo = {"full_name": name, "commit_sha": sha, "stars": row.get("stars"), "commits": len(rows)}
    repo.update(first_agent_config(dest, git, entries))
    part = root / "r" / (slug(name) + ".jsonl")
    tmp = part.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        fh.writelines(json.dumps(r) + "\n" for r in rows)
    (root / "r" / (slug(name) + ".repo.json")).write_text(json.dumps(repo), encoding="utf-8")
    tmp.replace(part)  # the commit rows land last, so a part on disk is complete
    return name, len(rows), (time.time() - t0) / 60


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--manifest", default=str(paths.MANIFEST))
    ap.add_argument("--cache", default=str(paths.CACHE))
    ap.add_argument("--out", required=True, help="the output folder, such as data/interim/corpus-authorship")
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args(argv)

    root, cache = Path(args.out), Path(args.cache)
    (root / "r").mkdir(parents=True, exist_ok=True)
    manifest = [json.loads(l) for l in Path(args.manifest).read_text(encoding="utf-8").splitlines() if l.strip()]
    todo = [m for m in manifest if not (root / "r" / (slug(m["full_name"]) + ".jsonl")).exists()]
    print("%d repositories, %d to collect" % (len(manifest), len(todo)), flush=True)

    entries = config_entries()
    errors = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(one, m, cache, root, entries): m["full_name"] for m in todo}
        for i, f in enumerate(as_completed(futures), 1):
            name = futures[f]
            try:
                _, n, minutes = f.result()
                print("  %3d/%d  %-40s %7d commits  %5.1f min" % (i, len(todo), name[:40], n, minutes), flush=True)
            except Exception as e:  # noqa: BLE001  one repository must not end the run
                errors.append({"full_name": name, "error": "%s: %s" % (type(e).__name__, str(e)[:300])})
                print("  %3d/%d  %-40s FAILED %s" % (i, len(todo), name[:40], str(e)[:120]), flush=True)

    with (root / "commits.jsonl").open("w", encoding="utf-8") as out, \
            (root / "repos.jsonl").open("w", encoding="utf-8") as repos:
        for m in manifest:
            part = root / "r" / (slug(m["full_name"]) + ".jsonl")
            if part.exists():
                out.write(part.read_text(encoding="utf-8"))
                repos.write((root / "r" / (slug(m["full_name"]) + ".repo.json")).read_text(encoding="utf-8") + "\n")
    (root / "errors.jsonl").write_text("".join(json.dumps(e) + "\n" for e in errors), encoding="utf-8")
    print("done: %d collected, %d failed" % (len(manifest) - len(errors), len(errors)), flush=True)
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
