"""Frequency discovery of marks the catalogue misses (docs/09, E9).

Counts every co-author, author and trailer-style line by how many repositories
it appears in, and lists those that recur in at least `min_repos`, were never
seen before 29 June 2021 (nothing that signed commits before then is an AI
tool), and that the catalogue neither catches nor files as a bot. The list is
for a person to read once: recurrence alone does not make a tool, since
prolific contributors recur too. Confirmed entries join the catalogue by dated
amendment.
"""

from __future__ import annotations

import re
from collections import defaultdict

import pandas as pd

from ..corpus.authorship import find_bot, find_mark

_IDENT = re.compile(r"^\s*(.*?)\s*<([^>]*)>\s*$")
_TRAILER = re.compile(r"^([A-Z][A-Za-z0-9-]{2,40}):\s+(\S.*)$")
_NOREPLY = re.compile(r"^\d+\+(.+)@users\.noreply\.github\.com$")
# Trailers people write by hand or that projects require; never a tool's mark on their own.
_HUMAN_TRAILERS = {"co-authored-by", "signed-off-by", "reviewed-by", "acked-by", "tested-by", "reported-by",
                   "suggested-by", "fixes", "closes", "resolves", "see", "note", "ref", "refs", "issue", "bug",
                   "part-of", "related", "cc", "pr", "change-id", "link"}
SINCE = pd.Timestamp("2021-06-29").timestamp()


def _key(name: str, email: str) -> str:
    e = (email or "").strip().lower()
    m = _NOREPLY.match(e)
    return (m.group(1) + "@github") if m else e


COLUMNS = ["full_name", "author_timestamp", "author_name", "author_email", "coauthors", "message"]


def _rows(commits):
    """Rows of one frame, or of each frame in turn, so a corpus can be read a repository at a time."""
    for frame in [commits] if isinstance(commits, pd.DataFrame) else commits:
        yield from frame[COLUMNS].itertuples(index=False)


def recurring_marks(commits, P: dict, min_repos: int = 3, since: float = SINCE) -> pd.DataFrame:
    """`commits` is a frame, or an iterable of frames (one per repository)."""
    stats: dict = defaultdict(lambda: {"repos": set(), "commits": 0, "first": None, "example": None})
    for row in _rows(commits):
        # one entry per (kind, key) per commit, however many lines repeat it
        seen: dict = {}
        for co in row.coauthors if isinstance(row.coauthors, (list, tuple)) else []:
            m = _IDENT.match(co)
            if m:
                seen.setdefault(("co-author", _key(m.group(1), m.group(2))), co.strip())
        seen.setdefault(("author", _key(row.author_name, row.author_email)), f"{row.author_name} <{row.author_email}>")
        for line in (row.message if isinstance(row.message, str) else "").splitlines():
            m = _TRAILER.match(line.strip())
            if m and m.group(1).lower() not in _HUMAN_TRAILERS:
                seen.setdefault(("line", line.strip()[:90]), line.strip()[:90])
        for (kind, key), example in seen.items():
            s = stats[(kind, key)]
            if s["example"] is None:
                s["example"] = example
            s["repos"].add(row.full_name)
            s["commits"] += 1
            s["first"] = row.author_timestamp if s["first"] is None else min(s["first"], row.author_timestamp)
    out = []
    for (kind, key), s in stats.items():
        if len(s["repos"]) < min_repos or s["first"] < since:
            continue
        probe = _probe(kind, s["example"])
        if find_mark(probe, P) or find_bot(probe, P):
            continue
        out.append({"kind": kind, "key": key, "example": s["example"], "repositories": len(s["repos"]),
                    "commits": s["commits"], "first_seen": pd.to_datetime(s["first"], unit="s").date()})
    cols = ["kind", "key", "example", "repositories", "commits", "first_seen"]
    return pd.DataFrame(out, columns=cols).sort_values(["repositories", "commits"], ascending=False,
                                                       ignore_index=True)


def _probe(kind: str, example: str) -> dict:
    if kind == "line":
        return {"author_name": "x", "author_email": "x@x", "coauthors": [], "message": example}
    if kind == "co-author":
        return {"author_name": "x", "author_email": "x@x", "coauthors": [example], "message": ""}
    m = _IDENT.match(example)
    name, email = (m.group(1), m.group(2)) if m else (example, "")
    return {"author_name": name, "author_email": email, "coauthors": [], "message": ""}
