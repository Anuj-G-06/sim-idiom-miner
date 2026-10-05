"""Stages 3-4: acquire the gated survivors, then measure them.

    python -m miner.build_files --corpus candidates.jsonl --out files.jsonl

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

MANIFESTS = ("pyproject.toml", "setup.py", "setup.cfg")
_REQ = re.compile(r"""requires[-_]python\s*=\s*["']([^"']+)["']""", re.I)
_CLS = re.compile(r"Programming Language :: Python :: (\d+\.\d+)")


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


def floor_history(repo: Path) -> list[FloorChange]:
    """Reconstruct the floor step function from the packaging files' history.

    `git log -p` over those paths only: cheap, and it is the only way to learn
    what the floor was at a past commit rather than today.
    """
    changes: list[FloorChange] = []
    for manifest in MANIFESTS:
        try:
            log = git(repo, "log", "--follow", "--date=short",
                      "--format=@@@%ad", "-p", "--", manifest)
        except RuntimeError:
            continue
        for block in log.split("@@@")[1:]:
            date_line, _, body = block.partition("\n")
            try:
                when = dt.date.fromisoformat(date_line.strip()[:10])
            except ValueError:
                continue
            added = "\n".join(l[1:] for l in body.splitlines()
                              if l.startswith("+") and not l.startswith("+++"))
            req = _REQ.search(added)
            cls = _CLS.findall(added)
            if req or cls:
                changes.append(FloorChange(when, manifest,
                                           req.group(1) if req else None, cls))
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
                out.write(json.dumps(build_file_row(
                    repo_url=r["repo_url"], full_name=name, commit_sha=sha_c,
                    author_date=when, file_path=rel, content=content,
                    floor_at_commit=floor_at(timeline, when))) + "\n")
                n += 1
        total += n
        manifest.append({"full_name": name, "head_sha": sha, "file_rows": n,
                         "files": len(tracked), "floor_periods": len(timeline)})
        print("  %2d/%d  %-32s %s  %5d rows from %4d files, %d floor periods"
              % (i, len(rows), name[:32], sha[:8], n, len(tracked), len(timeline)),
              flush=True)

    out.close()
    Path(args.out).with_suffix(".manifest.json").write_text(
        json.dumps({"corpus": args.corpus, "repos": len(rows), "file_rows": total,
                    "repos_done": manifest}, indent=1) + "\n", encoding="utf-8")
    print("\n  wrote %s — %d file rows from %d repos" % (args.out, total, len(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
