"""Stages 3-4: acquire the gated survivors, then measure them.

    python -m miner.build_files --corpus candidates.jsonl

Emits TWO tables, joined on `full_name`:

    repos.jsonl   one row per repo             API metadata, measured profile,
                                               and the floor step function
    files.jsonl   one row per (file, commit)   the per-file measurements

Reads candidates.jsonl (stage 2), clones each repo at its default branch, pins
the SHA, reconstructs the interpreter-floor step function from the packaging
files' own history, and writes ONE ROW PER (FILE, COMMIT).

It reads candidates, not corpus: the cut happens at stage 6, after these
columns exist. corpus.jsonl is this pipeline's OUTPUT, not its input.

Blobless clones (`--filter=blob:none`): full history metadata, blobs fetched on
demand. The alternative, a shallow clone, cannot answer historical questions at
all, and a full clone of fifty repos is tens of gigabytes.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

from .filetable import build_file_row, parse_commit_chain
from .floor import FloorChange, build_timeline, floor_at
from .rank_final import repo_profiles
from .repotable import build_repo_row

MANIFESTS = ("pyproject.toml", "setup.py", "setup.cfg")
# Python spells the same requirement two ways, and a parser that knows only
# one reports "no floor declared" for every project using the other:
#
#   pyproject.toml   requires-python = ">=3.10"     PEP 621
#   setup.py         python_requires=">=3.10"       setuptools
#   setup.cfg        python_requires = >=3.10       setuptools, unquoted
#
# Matching only `requires-python` is what left 9 of 20 repos floorless in the
# 5 Oct 2026 audit. The value may be unquoted (setup.cfg), so the alternation
# ends at a quote, comma or newline -- never mid-specifier, because the whole
# set expression is needed: ">=2.7, !=3.0.*, ... !=3.5.*" resolves to 3.6 and
# truncating it would report 2.7.
_REQ = re.compile(
    r"""^[^\S
]*                            # start of line, no comment before it
        (?:requires-python|python_requires)   # both spellings
        \s*=\s*
        (?:  "([^"]+)"                         # double quoted
          | '([^']+)'                          # single quoted
          | ([^
,#]+?)                        # bare, as setup.cfg writes it
        )\s*(?:,|\#|$)
    """, re.I | re.M | re.X)
_CLS = re.compile(r"Programming Language :: Python :: (\d+\.\d+)")


def declared_requires_python(text: str) -> str | None:
    """The declared requires-python specifier, in either spelling, or None.

    Returns the WHOLE specifier. Resolving it to a floor is floor.py's job,
    because it is a set expression and not a bound.
    """
    m = _REQ.search(text or "")
    if not m:
        return None
    return next(g for g in m.groups() if g is not None).strip()


def git(cwd: Path | None, *args: str, timeout: int = 1800) -> str:
    cmd = ["git"] + (["-C", str(cwd)] if cwd else []) + list(args)
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                       encoding="utf-8", errors="replace")
    if p.returncode != 0:
        raise RuntimeError((p.stderr or "")[:200])
    return p.stdout


def clone(full_name: str, dest: Path) -> str:
    """Blobless clone (or reuse), returning the pinned SHA."""
    if not (dest / ".git").exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        git(None, "clone", "--quiet", "--filter=blob:none",
            "https://github.com/%s.git" % full_name, str(dest))
    return git(dest, "rev-parse", "HEAD").strip()


def floor_state_at(text: str, when: dt.date, manifest: str) -> FloorChange | None:
    """What one manifest declared, read from its WHOLE contents at a commit.

    The whole contents, not a diff hunk. Trove classifiers are a SET spread
    over many lines, so a commit that re-sorts the block or adds one entry
    shows only the lines it touched -- and the minimum of a partial set is a
    floor that is too low. That read made four of twenty repositories appear
    to LOWER their floor over time, django-baton from 3.11 to 3.5 in 2025.
    """
    req = declared_requires_python(text)
    cls = _CLS.findall(text)
    if not (req or cls):
        return None
    return FloorChange(when, manifest, req, cls)


def floor_history(repo: Path, max_states: int = 400) -> list[FloorChange]:
    """Reconstruct the floor step function from the packaging files' history.

    One `git show <sha>:<manifest>` per commit that touched a manifest. That
    is more calls than reading `git log -p` once, but manifests change tens of
    times across a repo's life, not thousands, and it is the only way to see
    the file STATE rather than the lines one commit happened to edit.
    """
    changes: list[FloorChange] = []
    for manifest in MANIFESTS:
        try:
            # --reverse so commits arrive OLDEST FIRST. The date is recorded
            # to the day, so several commits in one day tie, and the stable
            # sort in build_timeline then preserves whatever order they came
            # in. Left as git's default -- newest first -- the floor appeared
            # to flip back and forth within a single day: django-baton read
            # 3.10 on 2026-07-01, 3.5 on 07-02, 3.10 again on 07-02.
            log = git(repo, "log", "--reverse", "--date=short",
                      "--format=%H %ad", "--", manifest)
        except RuntimeError:
            continue
        # The LAST max_states, not the first: the log is --reverse (oldest
        # first), so slicing from the front would drop the most recent floor
        # changes, which are the ones the window being analysed depends on.
        # Largest manifest history in the 20-repo sample is flask at 221.
        for line in log.splitlines()[-max_states:]:
            sha, _, date_s = line.partition(" ")
            try:
                when = dt.date.fromisoformat(date_s.strip()[:10])
            except ValueError:
                continue
            try:
                text = git(repo, "show", "%s:%s" % (sha, manifest))
            except RuntimeError:
                continue              # deleted at this commit, or renamed in
            state = floor_state_at(text, when, manifest)
            if state is not None:
                changes.append(state)
    return changes


def py_files(repo: Path, limit: int) -> list[str]:
    out = git(repo, "ls-files", "*.py").splitlines()
    return out[:limit]


def commit_chain(repo: Path, max_commits: int) -> dict[str, list]:
    """Every commit touching every file, newest first — one subprocess.

    `--no-merges` because a merge touches paths it did not change (MA-SZZ and
    PyRef both exclude them), and first-parent so a long-lived branch does not
    replay its whole history into the chain.
    """
    log = git(repo, "log", "--first-parent", "--no-merges",
              "--max-count=%d" % max_commits,
              "--format=@@@%H%x09%aI", "--name-only")
    return parse_commit_chain(log)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="miner.build_files", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--corpus", default="candidates.jsonl")
    ap.add_argument("--out", default="files.jsonl")
    ap.add_argument("--repos-out", default="repos.jsonl",
                    help="the repo-level table, joined on full_name")
    ap.add_argument("--workdir", default="../../_cache/sim-corpus")
    ap.add_argument("--repos", type=int, default=0, help="only the first N repos")
    ap.add_argument("--max-files", type=int, default=4000,
                    help="cap files per repo; home-assistant alone has 19,170")
    ap.add_argument("--max-chain", type=int, default=20,
                    help="cap commits kept per FILE (default 20, newest first)")
    ap.add_argument("--max-commits", type=int, default=20000,
                    help="cap commits walked per repo")
    args = ap.parse_args(argv)

    rows = [json.loads(l) for l in Path(args.corpus).read_text(encoding="utf-8").splitlines() if l.strip()]
    if args.repos:
        rows = rows[: args.repos]
    workdir = Path(args.workdir).resolve()

    out = Path(args.out).open("w", encoding="utf-8")
    repos_out = Path(args.repos_out).open("w", encoding="utf-8")
    manifest = []
    total = 0
    for i, r in enumerate(rows, 1):
        name = r["full_name"]
        dest = workdir / name.replace("/", "__")
        try:
            sha = clone(name, dest)
        except Exception as e:                                  # noqa: BLE001
            print("  %2d/%d  %-34s CLONE FAILED %s" % (i, len(rows), name[:34], e))
            manifest.append({"full_name": name, "error": str(e)[:120]})
            continue

        timeline = build_timeline(floor_history(dest))
        chain = commit_chain(dest, args.max_commits)
        tracked = set(py_files(dest, args.max_files))

        n = 0
        mine: list[dict] = []          # this repo's rows, for its profile
        for rel in sorted(tracked):
            entries = chain.get(rel) or []
            if not entries:
                continue                     # never touched in the window we walked
            # Content is read at HEAD. Each row still carries its OWN commit and
            # date, so the floor is resolved at that moment rather than today.
            # Reading each historical blob would be exact and costs one git call
            # per row; recorded as a limitation in the manifest instead.
            try:
                content = (dest / rel).read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            for sha_c, when in entries[: args.max_chain]:
                row = build_file_row(
                    full_name=name, commit_sha=sha_c, author_date=when,
                    file_path=rel, content=content,
                    floor_at_commit=floor_at(timeline, when))
                out.write(json.dumps(row) + "\n")
                mine.append(row)
                n += 1
        total += n

        # ---- the repo-level row, from the same pass ---------------------
        # Built here because this is the only place holding BOTH the
        # candidate metadata and the floor timeline. The timeline is
        # otherwise discarded once per-commit floors have been resolved.
        dates = sorted(x["author_date"] for x in mine) or [None]
        repos_out.write(json.dumps(build_repo_row(
            candidate=r, profile=repo_profiles(mine).get(name, {}),
            timeline=timeline, pinned_sha=sha,
            observed=(dates[0], dates[-1]))) + "\n")

        manifest.append({"full_name": name, "head_sha": sha, "file_rows": n,
                         "files": len(tracked), "floor_periods": len(timeline)})
        print("  %2d/%d  %-32s %s  %5d rows from %4d files, %d floor periods"
              % (i, len(rows), name[:32], sha[:8], n, len(tracked), len(timeline)),
              flush=True)

    out.close()
    repos_out.close()
    Path(args.out).with_suffix(".manifest.json").write_text(
        json.dumps({"corpus": args.corpus, "repos": len(rows), "file_rows": total,
                    "repos_done": manifest}, indent=1) + "\n", encoding="utf-8")
    print("\n  wrote %s   %d rows (one per repo)" % (args.repos_out, len(manifest)))
    print("  wrote %s   %d rows (one per file x commit)" % (args.out, total))
    print("  joined on full_name")
    return 0


if __name__ == "__main__":
    sys.exit(main())
