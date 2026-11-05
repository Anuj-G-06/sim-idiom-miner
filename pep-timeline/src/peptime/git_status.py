"""Dated status and target-version history for every PEP, mined from python/peps.

The PEP index API reports only each PEP's CURRENT status. When a PEP was
accepted, rejected or retargeted lives in the git history of the PEP sources:
every such event is a commit that edits the `Status:` or `Python-Version:`
header. This module replays those edits.

Method
------
One `git log -p -U0 -G'^(Status|Python-Version):'` pass over all PEP files,
including merge commits diffed against their first parent: PEP 405's move to
Final landed only in a merge, and a plain `git log -p` never shows merge diffs.
Only `+` lines inside the header block are kept (new-file line <= HEADER_LINES),
so the `Status:` examples in the bodies of PEP 1 and PEP 12 cannot leak in.

Caveats, surfaced rather than hidden
------------------------------------
* A commit date is when the PEP *document* changed. It can trail the actual
  pronouncement by days or, for `Final`, by years of bookkeeping (PEP 572 was
  marked Final in 2022; it shipped in Python 3.8 on 2019-10-14).
* History begins with the initial import on 2000-07-13. Earlier transitions of
  the first ~200 PEPs are not observable.
* PEP numbers were occasionally swapped (404 <-> 405 in 2011), so a number's
  history can mix two documents. Rare; left as-is.
"""

from __future__ import annotations

import json
import re
import subprocess
from collections import defaultdict
from datetime import datetime, UTC
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DERIVED = ROOT / "data" / "derived"
PEPS_REPO = ROOT / "cache" / "peps"

HEADER_LINES = 60

# Historical spellings in the header -> the vocabulary of PEP 1 today.
STATUS_ALIASES = {
    "Approved": "Accepted",
    "Acepted": "Accepted",       # typo present in the history
    "Complete": "Final",
    "Finished": "Final",
    "Replaced": "Superseded",
    "Withdrawal": "Withdrawn",
    "Postponed": "Deferred",
    "Incomplete": "Draft",       # pre-2002 status for drafts missing sections
    "April Fool!": "Rejected",   # PEP 401; the API itself reports it as Rejected
}

COMMIT = re.compile(r"^@@@([0-9a-f]{40})\|(.+)$")
NEWFILE = re.compile(r"^\+\+\+ (?:b/)?(?:.*/)?pep-(\d{4})\.(?:txt|rst)$")
HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")
FIELD = re.compile(r"^\+(Status|Python-Version):\s*(.*?)\s*$")


def normalize_status(raw: str) -> str | None:
    raw = raw.strip()
    if not raw:
        return None
    return STATUS_ALIASES.get(raw, raw)


def parse_log(lines) -> dict[int, dict[str, list[tuple[str, str, str]]]]:
    """-> {pep: {"Status": [(utc_iso, value, sha)], "Python-Version": [...]}} in log order."""
    events: dict[int, dict[str, list]] = defaultdict(lambda: {"Status": [], "Python-Version": []})
    sha = when = None
    pep: int | None = None
    newline = 0
    for line in lines:
        line = line.rstrip("\n")
        if m := COMMIT.match(line):
            sha = m.group(1)
            when = datetime.fromisoformat(m.group(2)).astimezone(UTC).isoformat(timespec="seconds")
            pep = None
            continue
        if line.startswith("+++ "):
            m = NEWFILE.match(line)
            pep = int(m.group(1)) if m else None
            continue
        if m := HUNK.match(line):
            newline = int(m.group(1))
            continue
        if line.startswith("+"):
            if pep is not None and newline <= HEADER_LINES and (f := FIELD.match(line)):
                value = f.group(2)
                if f.group(1) == "Status":
                    value = normalize_status(value)
                if value:
                    events[pep][f.group(1)].append((when, value, sha))
            newline += 1
    return events


def collapse(seq: list[tuple[str, str, str]]) -> list[dict]:
    """Chronological, with consecutive repeats removed (keeps the earliest of a run).

    Repeats come from the same edit being seen twice: once on a feature branch
    and once in the merge commit's first-parent diff.
    """
    out: list[dict] = []
    for when, value, sha in sorted(seq):
        if not out or out[-1]["value"] != value:
            out.append({"date": when, "value": value, "sha": sha})
    return out


def mine() -> dict[int, dict[str, list[dict]]]:
    cmd = ["git", "-C", str(PEPS_REPO), "log", "--reverse", "-p", "-U0",
           "--diff-merges=first-parent", "-G^(Status|Python-Version):",
           "--format=@@@%H|%aI", "--", "pep-*.txt", "pep-*.rst", "peps/pep-*.rst"]
    proc = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace", check=True)
    raw = parse_log(proc.stdout.splitlines())
    return {pep: {field: collapse(seq) for field, seq in fields.items()} for pep, fields in raw.items()}


def main() -> int:
    hist = mine()
    DERIVED.mkdir(parents=True, exist_ok=True)
    (DERIVED / "status_history.json").write_text(
        json.dumps({str(k): v for k, v in sorted(hist.items())}, indent=1), encoding="utf-8")
    n_status = sum(len(v["Status"]) for v in hist.values())
    n_ver = sum(len(v["Python-Version"]) for v in hist.values())
    print(f"PEPs with history: {len(hist)} | status states: {n_status} | python-version states: {n_ver}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
