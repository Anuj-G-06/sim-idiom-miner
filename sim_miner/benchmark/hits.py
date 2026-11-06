"""Run 1's scan: every rule of every agent run, over every (file, commit).

Run 1 wants to know which rules fire where, across the whole frame and every
rule run, before any repository is selected (docs/08-run-1.md). Spans for
every match are the benchmark's dataset and belong to the corpus that is
eventually selected; here a count per rule per file version is enough, and on
the 6 Oct corpus 41 rules had already produced 1.46 million spans.

    {"full_name", "commit_sha", "file_path", "hits": {run: {rule_id: n}}}

One row per file version that git could read, hits or not, so a version with
no hits stays distinguishable from one never scanned. A version that ast-grep
could not read, because Windows Defender blocked it as malware (#64), has
`"unread": true` and no hits; `by_version` leaves its path out. Each run is
scanned with its newest Python-version folder, which holds that run's complete
rule set.

The scan is ast-grep's CLI, pinned to the same version as ast-grep-py
(pyproject.toml). It runs all 671 rules in one pass per file version, where
detect.count() walks the tree once per rule: on 300 seeded-random versions
of the run-1 corpus the two gave the same count for every (file, rule), and
the CLI took 62 ms a file on one thread against 381 ms.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import re
import shutil
import subprocess
import sys
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

import yaml

from .. import paths
from ..corpus.measure import purge_incomplete
from ..corpus.version import parse as parse_version
from .build import read_repo_content, scratch, unreadable
from .detect import load_rules

# File versions per job, read from git at once, so a long history need not
# fit in memory and spreads over the workers. One job per repository left
# zulip/zulip's history on a single worker for hours while the rest sat idle.
# A job holds its versions' text until they are written out for the scan, and
# a file version averages 22 KB here with 37,729 over 100 KB, so jobs stay
# small; the CLI's start with all 671 rules is about 90 ms a job.
CHUNK = 500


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


def write_cli_rules(rules_root, runs, dest: Path) -> Path:
    """Each run's newest rules as CLI rule files, ids prefixed with the run.

    Only what detect.load_rules passes to ast-grep-py goes in (`rule`,
    `constraints`, `utils`), so both engines are given the same rule. Returns
    the sgconfig.yml that names them. A rule id repeated within a run is
    refused: count() keeps the last such rule, the CLI would add both.
    """
    dest = Path(dest)
    shutil.rmtree(dest, ignore_errors=True)
    (dest / "rules").mkdir(parents=True)
    for run, folder in newest_folders(rules_root).items():
        if runs and run not in runs:
            continue
        seen: set[str] = set()
        for f in sorted(folder.glob("*.yml")):
            doc = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
            if not doc.get("rule"):
                continue
            rule_id = doc.get("id") or f.stem
            if rule_id in seen:
                raise ValueError("%s has rule id %s twice" % (folder, rule_id))
            seen.add(rule_id)
            out = {"id": "%s/%s" % (run, rule_id), "language": "python",
                   "severity": "info", "rule": doc["rule"]}
            for optional in ("constraints", "utils"):
                if doc.get(optional):
                    out[optional] = doc[optional]
            (dest / "rules" / ("%s__%s" % (run, f.name))).write_text(
                yaml.safe_dump(out, sort_keys=False), encoding="utf-8")
    config = dest / "sgconfig.yml"
    config.write_text("ruleDirs:\n  - rules\n", encoding="utf-8")
    return config


def _binary() -> str:
    """The ast-grep CLI installed beside this interpreter, else the one on PATH."""
    here = Path(sys.executable).parent
    for name in ("ast-grep.exe", "ast-grep"):
        if (here / name).exists():
            return str(here / name)
    return shutil.which("ast-grep") or "ast-grep"


# One `::notice file=…,line=…,endLine=…,title=<rule id>::` line per match: the
# GitHub format, because --json repeats each match's source text.
_MATCH = re.compile(r"^::\w+ file=(.*?),line=\d+,endLine=\d+,title=(.*?)::")
# Nothing in a scan directory may be skipped as hidden or ignored.
_NO_IGNORE = [x for k in ("hidden", "dot", "vcs", "parent", "global") for x in ("--no-ignore", k)]


def cli_counts(config: Path, directory: Path) -> dict[str, Counter]:
    """file name -> rule id -> matches, for every file in `directory`."""
    p = subprocess.run(
        [_binary(), "scan", "-c", str(config), "--format", "github", "-j", "1",
         *_NO_IGNORE, str(directory)],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        raise RuntimeError("ast-grep scan exited %d: %s" % (p.returncode, p.stderr[:300]))
    out: dict[str, Counter] = {}
    for line in p.stdout.splitlines():
        m = _MATCH.match(line)
        if m:
            out.setdefault(m.group(1).replace("\\", "/").rsplit("/", 1)[-1], Counter())[m.group(2)] += 1
    return out


def _scan(job) -> tuple[str, int, list[dict]]:
    full_name, parts, pairs, cache, config = job
    blobs = read_repo_content(Path(cache) / full_name.replace("/", "__"), pairs)
    names: dict[str, tuple[str, str]] = {}
    with scratch("sim-hits-") as tmp:
        for i, (sha, path) in enumerate(pairs):
            text = blobs.get((sha, path))
            if text is None:
                continue
            names["%d.py" % i] = (sha, path)
            Path(tmp, "%d.py" % i).write_text(text, encoding="utf-8", newline="")
        del blobs
        counts = cli_counts(config, Path(tmp)) if names else {}
        unread = unreadable(Path(tmp), names)
    rows = []
    for name, (sha, path) in names.items():
        if name in unread:
            rows.append({"full_name": full_name, "commit_sha": sha, "file_path": path, "hits": {},
                         "unread": True})
            continue
        by_run: dict[str, dict[str, int]] = {}
        for key, n in sorted(counts.get(name, {}).items()):
            run, _, rule_id = key.partition("/")
            by_run.setdefault(run, {})[rule_id] = n
        rows.append(
            {"full_name": full_name, "commit_sha": sha, "file_path": path, "hits": by_run}
        )
    return full_name, parts, rows


def by_version(rows: list[dict]) -> dict[tuple[str, str], dict]:
    """(commit, path) -> hits, from one repository's rows, leaving out every version of a path
    that has an unread version (#64). Such a path reads as no matches throughout: counted as
    empty only where it was blocked, it would show instances that vanish and come back."""
    unread = {r["file_path"] for r in rows if r.get("unread")}
    return {(r["commit_sha"], r["file_path"]): r["hits"] for r in rows if r["file_path"] not in unread}


def _window(name: str, pairs: list, commits: Path, spans: dict, since: float) -> list:
    """The versions a window starting at `since` needs: every version committed from then on, and
    each path's last version before it, which is the state the window opens with.

    Earlier versions cannot change anything inside the window: a version stands until the path's
    next one (profile.timeline.rebuild), and a version with no scan row reads as no matches.
    """
    from ..profile.run import read  # noqa: PLC0415

    rows = read(commits, spans.get(name, []))
    when = {r["commit_sha"]: (r["committer_timestamp"], r["commit_order"]) for r in rows}
    keep, last_before = [], {}
    for sha, path in pairs:
        t, order = when.get(sha, (None, -1))
        if t is not None and t >= since:
            keep.append((sha, path))
        elif path not in last_before or order > last_before[path][0]:
            last_before[path] = (order, sha)
    keep.extend((sha, path) for path, (_o, sha) in last_before.items())
    return keep


def _jobs(files: Path, cache: str, skip: set[str], config: Path, since: float | None = None):
    """Each repository's versions in jobs of at most CHUNK, tagged with how many it has."""
    spans = None
    if since is not None:
        from ..profile.run import index  # noqa: PLC0415

        spans = index(paths.REPO_COMMITS)
    for name, pairs in _repos(files, skip):
        if since is not None:
            pairs = _window(name, pairs, paths.REPO_COMMITS, spans, since)
        parts = -(-len(pairs) // CHUNK)
        for i in range(parts):
            yield name, parts, pairs[i * CHUNK : (i + 1) * CHUNK], cache, config


def _repos(files: Path, skip: set[str]):
    """(repository, its versions), streamed: measure writes each repo's rows together."""
    name, pairs, seen = None, [], set()
    with files.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            r = json.loads(line)
            if r["full_name"] != name:
                if name is not None and name not in skip:
                    yield name, pairs
                if r["full_name"] in seen:
                    raise ValueError("%s's rows are not contiguous in %s" % (r["full_name"], files))
                name, pairs = r["full_name"], []
                seen.add(name)
            pairs.append((r["commit_sha"], r["file_path"]))
    if name is not None and name not in skip:
        yield name, pairs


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
    ap.add_argument("--since", default=None,
                    help="YYYY-MM-DD: scan only the versions a window from this date needs (docs/12): "
                         "those committed from then on, and each path's last version before it")
    args = ap.parse_args(argv)

    out = Path(args.out)
    done_log = out.with_suffix(".done")
    done: set[str] = set()
    if args.resume and done_log.exists():
        done = set(done_log.read_text(encoding="utf-8").split())
        purge_incomplete([out], done)
    _rule_manifest(out.with_name(out.stem + ".rules.json"), args.rules_root, args.runs)
    # Kept beside the output, so the rules a result was counted with can be read.
    config = write_cli_rules(args.rules_root, args.runs, out.with_name(out.stem + ".sgrules"))
    n_rules = len(list((config.parent / "rules").glob("*.yml")))
    print("  %d rules; %d repositories already scanned" % (n_rules, len(done)), flush=True)

    mode = "a" if args.resume else "w"
    since = None
    if args.since:
        import datetime as _dt  # noqa: PLC0415

        since = _dt.datetime.strptime(args.since, "%Y-%m-%d").replace(tzinfo=_dt.timezone.utc).timestamp()
    # What was scanned, beside the output: tables over a whole history read a windowed scan as
    # "no matches" before the window.
    out.with_name(out.stem + ".scope.json").write_text(
        json.dumps({"since": args.since, "files": str(args.files)}, indent=1) + "\n", encoding="utf-8")
    jobs = _jobs(Path(args.files), args.cache, done, config, since)
    pool = None
    if args.workers > 1:
        pool = Pool(args.workers)
        results = pool.imap_unordered(_scan, jobs)
    else:
        results = map(_scan, jobs)
    n_repos = n_rows = 0
    left: dict[str, int] = {}
    got: dict[str, int] = {}
    with out.open(mode, encoding="utf-8") as fh, done_log.open(mode, encoding="utf-8") as dl:
        for full_name, parts, rows in results:
            # Each job's rows, flushed, and a repository's name in the done log
            # once all its jobs' rows are: a name in the log means its rows are
            # complete. Jobs finish out of order, so a repository's rows need
            # not be contiguous; resume purges any repository not in the log.
            fh.writelines(json.dumps(r) + "\n" for r in rows)
            fh.flush()
            n_rows += len(rows)
            left[full_name] = left.get(full_name, parts) - 1
            got[full_name] = got.get(full_name, 0) + len(rows)
            if left[full_name]:
                continue
            del left[full_name]
            dl.write(full_name + "\n")
            dl.flush()
            n_repos += 1
            print("  %4d  %-40s %7d versions" % (n_repos, full_name[:40], got.pop(full_name)),
                  flush=True)
    if pool:
        pool.close()
        pool.join()
    print("  wrote %s  %d rows over %d repositories" % (out, n_rows, n_repos))
    return 0


if __name__ == "__main__":
    sys.exit(main())
