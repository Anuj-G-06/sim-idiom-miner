"""Commit table and per-PEP commit chains for python/peps.

    uv run python -m peptime.commits

One row per commit: author, dates, full message, the PEPs it touched, and -
as GROUND TRUTH for the message analysis - every header change in its diff,
with both the old and the new value (`-Status: Draft` / `+Status: Accepted`).

Merge commits are kept in the table but flagged: their messages ("Merge pull
request #123 ...") describe a merge, not an edit, so they are excluded from
message-semantics work. Their first-parent diffs still count for header
changes, which is how PEP 405's move to Final (made only in a merge) is seen.
"""

from __future__ import annotations

import json
import re
import subprocess
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

from peptime.git_status import HEADER_LINES, normalize_status

ROOT = Path(__file__).resolve().parents[2]
DERIVED = ROOT / "data" / "derived"
PEPS_REPO = ROOT / "cache" / "peps"

PEP_PATH = re.compile(r"(?:^|/)pep-(\d{4})(?:\.(?:txt|rst)$|/)")
US, RS = "\x1f", "\x1e"


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(PEPS_REPO), *args], capture_output=True,
                          encoding="utf-8", errors="replace", check=True).stdout


def utc(iso: str) -> str:
    return datetime.fromisoformat(iso).astimezone(UTC).isoformat(timespec="seconds")


def metadata() -> dict[str, dict]:
    fmt = US.join(["%H", "%P", "%an", "%ae", "%aI", "%cn", "%cI", "%s", "%b"]) + RS
    out = {}
    for rec in git("log", f"--format={fmt}").split(RS):
        rec = rec.strip("\n")
        if not rec:
            continue
        sha, parents, an, ae, ad, cn, cd, subj, body = rec.split(US)
        out[sha] = {"sha": sha, "merge": len(parents.split()) > 1, "author": an, "author_email": ae,
                    "authored": utc(ad), "committer": cn, "committed": utc(cd),
                    "subject": subj.strip(), "body": body.strip(), "peps": [],
                    "status_changes": [], "version_changes": [], "created_peps": []}
    return out


def touched(commits: dict[str, dict]) -> None:
    sha = None
    for line in git("log", "--no-merges", "--format=@@@%H", "--name-only").splitlines():
        if line.startswith("@@@"):
            sha = line[3:]
            continue
        m = PEP_PATH.search(line.strip())
        if m and sha in commits:
            n = int(m.group(1))
            if n not in commits[sha]["peps"]:
                commits[sha]["peps"].append(n)


def header_changes(commits: dict[str, dict]) -> None:
    """Old and new Status / Python-Version values per (commit, PEP), from -U0 diffs."""
    log = git("log", "-p", "-U0", "--diff-merges=first-parent", "-G^(Status|Python-Version):",
              "--format=@@@%H", "--", "pep-*.txt", "pep-*.rst", "peps/pep-*.rst")
    sha, pep_old, pep_new = None, None, None
    old_line = new_line = 0
    seen: dict[tuple[str, int], dict] = defaultdict(lambda: {"Status": [None, None], "Python-Version": [None, None]})
    for line in log.splitlines():
        if line.startswith("@@@"):
            sha = line[3:]
            continue
        if line.startswith("--- "):
            m = re.search(r"pep-(\d{4})\.(?:txt|rst)$", line)
            pep_old = int(m.group(1)) if m else None
            continue
        if line.startswith("+++ "):
            m = re.search(r"pep-(\d{4})\.(?:txt|rst)$", line)
            pep_new = int(m.group(1)) if m else None
            continue
        if m := re.match(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@", line):
            old_line, new_line = int(m.group(1)), int(m.group(2))
            continue
        if line.startswith("-") and not line.startswith("---"):
            if (f := re.match(r"^-(Status|Python-Version):\s*(.*?)\s*$", line)) and pep_old and old_line <= HEADER_LINES:
                seen[(sha, pep_old)][f.group(1)][0] = f.group(2)
            old_line += 1
        elif line.startswith("+") and not line.startswith("+++"):
            if (f := re.match(r"^\+(Status|Python-Version):\s*(.*?)\s*$", line)) and pep_new and new_line <= HEADER_LINES:
                seen[(sha, pep_new)][f.group(1)][1] = f.group(2)
            new_line += 1
    for (sha, pep), fields in seen.items():
        if sha not in commits:
            continue
        c = commits[sha]
        old, new = fields["Status"]
        old_n, new_n = (normalize_status(old) if old else None), (normalize_status(new) if new else None)
        if new_n and old_n is None:
            c["created_peps"].append({"pep": pep, "status": new_n})
        elif new_n and old_n and new_n != old_n:
            c["status_changes"].append({"pep": pep, "old": old_n, "new": new_n})
        vo, vn = fields["Python-Version"]
        if vn and vo and vn != vo:
            c["version_changes"].append({"pep": pep, "old": vo, "new": vn})


def chains(commits: dict[str, dict]) -> dict[int, list[str]]:
    """PEP -> its non-merge commits in authored order."""
    by_pep: dict[int, list[tuple[str, str]]] = defaultdict(list)
    for c in commits.values():
        if not c["merge"]:
            for p in c["peps"]:
                by_pep[p].append((c["authored"], c["sha"]))
    return {p: [s for _, s in sorted(v)] for p, v in sorted(by_pep.items())}


def main() -> int:
    commits = metadata()
    touched(commits)
    header_changes(commits)
    rows = sorted(commits.values(), key=lambda c: c["authored"])
    DERIVED.mkdir(parents=True, exist_ok=True)
    (DERIVED / "commits.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    ch = chains(commits)
    (DERIVED / "chains.json").write_text(json.dumps({str(k): v for k, v in ch.items()}), encoding="utf-8")
    n_merge = sum(c["merge"] for c in rows)
    n_status = sum(1 for c in rows if c["status_changes"])
    print(f"commits: {len(rows)} (merges {n_merge}) | touching a PEP: {sum(1 for c in rows if c['peps'])} "
          f"| with status change: {n_status} | with version change: {sum(1 for c in rows if c['version_changes'])} "
          f"| PEP chains: {len(ch)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
