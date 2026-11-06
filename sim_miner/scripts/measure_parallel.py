"""Measure many repositories at once: one measure process per repository.

measure walks one repository at a time, and run 2 has 1,325. Each repository
gets its own directory under ROOT, so a repository that fails or is killed is
measured again alone, and merge_measure_shards joins the directories after.
Run 1's re-run under criterion B4 (#34) used the same layout.

    python -m sim_miner.scripts.measure_parallel CANDIDATES MANIFEST ROOT --workers 6

ROOT/r/<owner>__<name>/ holds candidates.jsonl (that repository's row), the
four tables, files.manifest.json and measure.log. ROOT/exit.log records each
repository's exit code and minutes. measure writes a repository's row in
repos.jsonl last, so a directory with that row is done and skipped on a rerun;
any other directory is measured again from the start.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .. import paths

TABLES = {"--out": "files.jsonl", "--repos-out": "repos.jsonl",
          "--commits-out": "repo_commits.jsonl", "--removals-out": "file_removals.jsonl",
          "--merged-out": "merged_commits.jsonl"}
# measure prints CLONE FAILED and exits 0, so a clean exit without a repo row is a failure.
NO_REPO_ROW = 99


def slug(full_name: str) -> str:
    return full_name.replace("/", "__")


def _done(d: Path, full_name: str) -> bool:
    f = d / "repos.jsonl"
    if not f.exists():
        return False
    return any(json.loads(l)["full_name"] == full_name
               for l in f.read_text(encoding="utf-8").splitlines() if l.strip())


def pending(rows: list[dict], root: Path) -> list[dict]:
    """The rows not yet measured, in their order."""
    return [r for r in rows if not _done(root / "r" / slug(r["full_name"]), r["full_name"])]


def prepare(row: dict, root: Path) -> Path:
    d = root / "r" / slug(row["full_name"])
    d.mkdir(parents=True, exist_ok=True)
    (d / "candidates.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
    return d


def command(d: Path, manifest: Path, cache: Path, timeout: int | None = None) -> list[str]:
    argv = [sys.executable, "-m", "sim_miner.corpus.measure",
            "--corpus", str(d / "candidates.jsonl"), "--manifest", str(manifest),
            "--workdir", str(cache)]
    for flag, table in TABLES.items():
        argv += [flag, str(d / table)]
    if timeout:
        argv += ["--timeout", str(timeout)]
    return argv


def _measure(row: dict, root: Path, manifest: Path, cache: Path,
             timeout: int | None = None) -> tuple[str, int, float]:
    d = prepare(row, root)
    t0 = time.time()
    with (d / "measure.log").open("w", encoding="utf-8") as log:
        rc = subprocess.run(command(d, manifest, cache, timeout), stdout=log,
                            stderr=subprocess.STDOUT, cwd=paths.REPO).returncode
    if rc == 0 and not _done(d, row["full_name"]):
        rc = NO_REPO_ROW
    return row["full_name"], rc, (time.time() - t0) / 60


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("candidates")
    ap.add_argument("manifest")
    ap.add_argument("root")
    ap.add_argument("--cache", default=str(paths.CACHE))
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--timeout", type=int, default=None,
                    help="seconds one git call may take; measure's own default when unset")
    a = ap.parse_args(argv)
    root, manifest, cache = Path(a.root), Path(a.manifest).resolve(), Path(a.cache).resolve()
    rows = [json.loads(l) for l in Path(a.candidates).read_text(encoding="utf-8").splitlines()
            if l.strip()]
    todo = pending(rows, root)
    print("  %d repositories, %d already measured, %d to go"
          % (len(rows), len(rows) - len(todo), len(todo)), flush=True)
    failed = 0
    with ThreadPoolExecutor(a.workers) as pool, (root / "exit.log").open("a", encoding="utf-8") as ex:
        futures = [pool.submit(_measure, r, root, manifest, cache, a.timeout) for r in todo]
        for i, fut in enumerate(as_completed(futures), 1):
            name, rc, minutes = fut.result()
            failed += rc != 0
            ex.write("%s exit %d %.1f min\n" % (name, rc, minutes))
            ex.flush()
            print("  %4d/%d  %-44s exit %d  %5.1f min" % (i, len(todo), name[:44], rc, minutes),
                  flush=True)
    print("  done: %d measured, %d exited non-zero" % (len(todo) - failed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
