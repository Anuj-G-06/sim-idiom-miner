"""Count lines and files per commit for a manifest's repositories (docs/09, tier 3 inputs).

Reuses the clones collect_authorship.py walked, fetches any file contents they
deferred (content.backfill), then writes every non-merge commit's counts
(commit_churn.churn). Resumable per repository.

    python -m sim_miner.scripts.collect_churn --manifest FILE --out DIR [--workers 4] [--timeout 1800]

One git call may take `--timeout` seconds. Thirty minutes covers every corpus
repository but one: bitwire-it/ipblocklist rewrites lists of millions of lines
in each commit, and its count was finished alone with a longer limit.
"""

from __future__ import annotations

import argparse
import functools
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .. import paths
from ..corpus.commit_churn import churn
from ..corpus.content import backfill
from ..corpus.measure import git
from .collect_authorship import slug


def one(name: str, cache: Path, root: Path, run=git) -> tuple[str, int, float]:
    t0 = time.time()
    dest = cache / slug(name)
    if not (dest / ".git").exists() and not (dest / "HEAD").exists():
        raise FileNotFoundError("no clone at %s; run collect_authorship first" % dest)
    backfill(dest, run)
    counts = churn(dest, run)
    part = root / "r" / (slug(name) + ".churn.jsonl")
    tmp = part.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        fh.writelines(json.dumps({"full_name": name, "commit_sha": sha, **c}) + "\n" for sha, c in counts.items())
    tmp.replace(part)
    return name, len(counts), (time.time() - t0) / 60


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--manifest", default=str(paths.MANIFEST))
    ap.add_argument("--cache", default=str(paths.CACHE))
    ap.add_argument("--out", required=True, help="the output folder, such as data/interim/corpus-authorship")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--timeout", type=int, default=1800, help="seconds one git call may take")
    args = ap.parse_args(argv)
    run = functools.partial(git, timeout=args.timeout)

    root, cache = Path(args.out), Path(args.cache)
    names = [json.loads(l)["full_name"] for l in Path(args.manifest).read_text(encoding="utf-8").splitlines() if l.strip()]
    collected = {json.loads(l)["full_name"] for l in (root / "repos.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()}
    names = [n for n in names if n in collected]
    todo = [n for n in names if not (root / "r" / (slug(n) + ".churn.jsonl")).exists()]
    print("%d repositories, %d to count" % (len(names), len(todo)), flush=True)

    errors = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(one, n, cache, root, run): n for n in todo}
        for i, f in enumerate(as_completed(futures), 1):
            name = futures[f]
            try:
                _, n, minutes = f.result()
                print("  %3d/%d  %-40s %7d commits  %5.1f min" % (i, len(todo), name[:40], n, minutes), flush=True)
            except Exception as e:  # noqa: BLE001  one repository must not end the run
                errors.append({"full_name": name, "error": "%s: %s" % (type(e).__name__, str(e)[:300])})
                print("  %3d/%d  %-40s FAILED %s" % (i, len(todo), name[:40], str(e)[:120]), flush=True)

    with (root / "churn.jsonl").open("w", encoding="utf-8") as out:
        for n in names:
            part = root / "r" / (slug(n) + ".churn.jsonl")
            if part.exists():
                out.write(part.read_text(encoding="utf-8"))
    (root / "churn_errors.jsonl").write_text("".join(json.dumps(e) + "\n" for e in errors), encoding="utf-8")
    print("done: %d counted, %d failed" % (len(names) - len(errors), len(errors)), flush=True)
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
