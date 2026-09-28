"""Per-line authorship dates from git, for age-fair idiom scoring.

WHY THIS EXISTS
---------------
An idiom cannot be "not adopted" before it exists. `X | None` (PEP 604) shipped
with Python 3.10 on 2021-10-04; a line written in 2021-03 that says
`Optional[str]` was not a lazy choice, it was the only choice. Scoring it as
non-idiomatic is simply wrong.

So every idiom instance is joined to the authoring date of its line, and that
date is compared against the Python release in which the idiom became
available. Instances whose idiom did not yet exist are excluded from the
age-fair adoption rate.

DETERMINISM
-----------
The analysed snapshot has no .git, so the repo is cloned and pinned to the exact
commit whose tree matches the snapshot byte-for-byte (newline-normalised).
`resolve_snapshot_commit` finds that commit by comparing git blob hashes rather
than trusting the version string - the snapshot reports 3.3.1 but is actually
post-3.3.1 main. Given the pinned SHA, blame output is fully reproducible.

KNOWN BIAS (surfaced as a limitation, not hidden)
-------------------------------------------------
`git blame` reports the commit that LAST TOUCHED a line, not when the logic was
conceived. A reformat, a lint autofix, or a file move restamps lines with a
newer date. That biases dates NEWER, which makes "the idiom was available"
more often true - i.e. it errs toward judging code rather than excusing it.
`-w -M` reduces this by ignoring whitespace-only changes and following moves
within a file.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path

ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _git(clone: Path, *args: str, timeout: int = 600) -> str:
    proc = subprocess.run(
        ["git", *args], cwd=clone, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=timeout,
    )
    return proc.stdout or ""


def _blob_sha(raw: bytes) -> str:
    """git's blob hash of the newline-normalised content."""
    raw = raw.replace(b"\r\n", b"\n")
    return hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()


def local_blob_hashes(repo_root: Path, trees: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for tree in trees:
        base = repo_root / tree
        if not base.exists():
            continue
        for p in base.rglob("*.py"):
            if "__pycache__" in p.parts:
                continue
            out[p.relative_to(repo_root).as_posix()] = _blob_sha(p.read_bytes())
    return out


def resolve_snapshot_commit(
    clone: Path, repo_root: Path, trees: list[str], branch: str = "origin/main", scan: int = 250
) -> dict:
    """Find the commit whose tree matches the local snapshot exactly.

    Compares git blob hashes for every .py file under `trees`. Returns the best
    match with its score so a partial match is visible rather than silently
    accepted.
    """
    want = local_blob_hashes(repo_root, trees)
    prefixes = tuple(f"{t}/" for t in trees)
    best = None
    for line in _git(clone, "log", branch, "--format=%H %cI", "-n", str(scan)).strip().splitlines():
        parts = line.split()
        if len(parts) < 2:
            continue
        sha, date = parts[0], parts[1]
        tree: dict[str, str] = {}
        for row in _git(clone, "ls-tree", "-r", sha).splitlines():
            if "\t" not in row:
                continue
            meta, path = row.split("\t", 1)
            bits = meta.split()
            if len(bits) >= 3 and path.endswith(".py") and path.startswith(prefixes):
                tree[path] = bits[2]
        union = set(want) | set(tree)
        matched = sum(1 for p in (set(want) & set(tree)) if want[p] == tree[p])
        score = matched / len(union) if union else 0.0
        if best is None or score > best["score"]:
            best = {
                "commit": sha, "date": date, "score": score,
                "files_matched": matched, "files_local": len(want), "files_in_commit": len(tree),
                "exact": score == 1.0,
            }
        if score == 1.0:
            break
    return best or {"commit": None, "score": 0.0, "exact": False}


def blame_file(clone: Path, commit: str, path: str) -> dict[int, str]:
    """line number -> author date (YYYY-MM-DD) for one file at `commit`.

    Uses --line-porcelain with -w (ignore whitespace) and -M (follow moves), so
    reformatting does not restamp every line with today's date.
    """
    out = _git(clone, "blame", "--line-porcelain", "-w", "-M", commit, "--", path)
    dates: dict[int, str] = {}
    cur_line = None
    for row in out.splitlines():
        if re.match(r"^[0-9a-f]{40} \d+ \d+", row):
            cur_line = int(row.split()[2])
        elif row.startswith("author-time ") and cur_line is not None:
            ts = int(row.split()[1])
            # UTC, deterministic - no local timezone dependence
            import datetime as _dt
            dates[cur_line] = _dt.datetime.fromtimestamp(ts, _dt.timezone.utc).strftime("%Y-%m-%d")
            cur_line = None
    return dates


def blame_tree(clone: Path, commit: str, files: list[str]) -> tuple[dict[str, dict[int, str]], list[dict]]:
    """Blame many files. Returns (per-file line->date, failures)."""
    blames: dict[str, dict[int, str]] = {}
    failures: list[dict] = []
    for f in files:
        try:
            d = blame_file(clone, commit, f)
            if d:
                blames[f] = d
            else:
                failures.append({"file": f, "error": "empty blame output"})
        except subprocess.TimeoutExpired:
            failures.append({"file": f, "error": "blame timed out"})
        except Exception as exc:  # noqa: BLE001 - record, never abort the run
            failures.append({"file": f, "error": f"{type(exc).__name__}: {exc}"})
    return blames, failures


def repo_span(clone: Path) -> dict:
    first = _git(clone, "log", "--reverse", "--format=%cI").splitlines()
    last = _git(clone, "log", "-1", "--format=%cI").strip()
    return {"first_commit_date": first[0] if first else None, "head_date": last}


def load_release_dates(taxonomy_dir: Path) -> dict:
    p = taxonomy_dir / "python_releases.json"
    if not p.exists():
        return {}
    data = json.loads(p.read_text(encoding="utf-8"))
    return {k: v for k, v in data.items() if not k.startswith("_")}
