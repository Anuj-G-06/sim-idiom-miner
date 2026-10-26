"""Run 1's scan: every rule of every agent run, over every (file, commit).

Run 1 wants to know which rules fire where, across the whole frame and every
rule run, before any repository is selected (docs/08-run-1.md). Spans for
every match are the benchmark's dataset and belong to the corpus that is
eventually selected; here a count per rule per file version is enough, and on
the 6 Oct corpus 41 rules had already produced 1.46 million spans.

    {"full_name", "commit_sha", "file_path", "hits": {run: {rule_id: n}}}

One row per file version that could be read, hits or not, so a version with
no hits stays distinguishable from one never scanned. Each run is scanned with
its newest Python-version folder, which holds that run's complete rule set,
and every rule of every run shares ONE parse per file version.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import sys
from multiprocessing import Pool
from pathlib import Path

from .. import paths
from ..corpus.measure import purge_incomplete
from ..corpus.version import parse as parse_version
from .build import read_repo_content
from .detect import count, load_rules

# File versions read from git at once, so a long history need not fit in memory.
CHUNK = 2000


def newest_folders(rules_root) -> dict[str, Path]:
    """Each run's newest Python-version folder, compared as versions."""
    out = {}
    for run in sorted(p for p in Path(rules_root).iterdir() if p.is_dir()):
        versions = [p for p in run.iterdir() if p.is_dir() and parse_version(p.name)]
        if versions:
            out[run.name] = max(versions, key=lambda p: parse_version(p.name))
    return out


def load_runs(rules_root, runs=None) -> list:
    """Every rule of every run, its id prefixed with the run so one parse serves all."""
    rules = []
    for run, folder in newest_folders(rules_root).items():
        if runs and run not in runs:
            continue
        for r in load_rules(folder):
            rules.append(dataclasses.replace(r, rule_id="%s/%s" % (run, r.rule_id)))
    return rules


_RULES: list = []


def _init(rules_root, runs) -> None:
    global _RULES
    _RULES = load_runs(rules_root, runs)


def _scan(job) -> tuple[str, list[dict]]:
    full_name, pairs, cache = job
    repo = Path(cache) / full_name.replace("/", "__")
    rows = []
    for i in range(0, len(pairs), CHUNK):
        part = pairs[i : i + CHUNK]
        blobs = read_repo_content(repo, part)
        for sha, path in part:
            text = blobs.get((sha, path))
            if text is None:
                continue
            by_run: dict[str, dict[str, int]] = {}
            for key, n in count(text, _RULES).items():
                run, _, rule_id = key.partition("/")
                by_run.setdefault(run, {})[rule_id] = n
            rows.append(
                {"full_name": full_name, "commit_sha": sha, "file_path": path, "hits": by_run}
            )
    return full_name, rows


def _jobs(files: Path, cache: str, skip: set[str]):
    """One job per repository, streamed: measure writes each repo's rows together."""
    name, pairs, seen = None, [], set()
    with files.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            r = json.loads(line)
            if r["full_name"] != name:
                if name is not None and name not in skip:
                    yield name, pairs, cache
                if r["full_name"] in seen:
                    raise ValueError("%s's rows are not contiguous in %s" % (r["full_name"], files))
                name, pairs = r["full_name"], []
                seen.add(name)
            pairs.append((r["commit_sha"], r["file_path"]))
    if name is not None and name not in skip:
        yield name, pairs, cache


def _rule_manifest(dest: Path, rules_root, runs) -> None:
    """Which folder of which run was used, fingerprinted, so a result can name its rules."""
    doc = {}
    for run, folder in newest_folders(rules_root).items():
        if runs and run not in runs:
            continue
        files = sorted(folder.glob("*.yml"))
        doc[run] = {
            "folder": folder.name,
            "rules": len(files),
            "sha256": hashlib.sha256(b"".join(f.read_bytes() for f in files)).hexdigest(),
        }
    dest.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="sim_miner.benchmark.hits",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--files", default=str(paths.FILES))
    ap.add_argument("--cache", default=str(paths.CACHE))
    ap.add_argument("--rules-root", default=str(paths.RULES))
    ap.add_argument("--runs", nargs="*", default=None, help="only these runs; default every run")
    ap.add_argument("--out", default=str(paths.HITS))
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--resume", action="store_true",
                    help="append, skipping repositories already scanned")
    args = ap.parse_args(argv)

    out = Path(args.out)
    done_log = out.with_suffix(".done")
    done: set[str] = set()
    if args.resume and done_log.exists():
        done = set(done_log.read_text(encoding="utf-8").split())
        purge_incomplete([out], done)
    _rule_manifest(out.with_name(out.stem + ".rules.json"), args.rules_root, args.runs)
    n_rules = len(load_runs(args.rules_root, args.runs))
    print("  %d rules; %d repositories already scanned" % (n_rules, len(done)), flush=True)

    mode = "a" if args.resume else "w"
    jobs = _jobs(Path(args.files), args.cache, done)
    pool = None
    if args.workers > 1:
        pool = Pool(args.workers, initializer=_init, initargs=(args.rules_root, args.runs))
        results = pool.imap_unordered(_scan, jobs)
    else:
        _init(args.rules_root, args.runs)
        results = map(_scan, jobs)
    n_repos = n_rows = 0
    with out.open(mode, encoding="utf-8") as fh, done_log.open(mode, encoding="utf-8") as dl:
        for full_name, rows in results:
            # A repository's rows, then its name in the done log, each flushed:
            # a name in the log means its rows are complete.
            fh.writelines(json.dumps(r) + "\n" for r in rows)
            fh.flush()
            dl.write(full_name + "\n")
            dl.flush()
            n_repos += 1
            n_rows += len(rows)
            print("  %4d  %-40s %7d versions" % (n_repos, full_name[:40], len(rows)), flush=True)
    if pool:
        pool.close()
        pool.join()
    print("  wrote %s  %d rows over %d repositories" % (out, n_rows, n_repos))
    return 0


if __name__ == "__main__":
    sys.exit(main())
