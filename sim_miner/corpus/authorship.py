"""Who wrote a commit: the labels of criterion B6 (docs/09-ai-authorship.md).

Mining records commits raw (repo_commits.jsonl, merged_commits.jsonl) and
does not classify. This reads those rows and the `ai:` block of
criterion-v1.yaml, and gives each commit one label, the first that applies:

    declared_ai  a mark from the catalogue, in a field the tool writes itself
    bot          an automation account or a rule-based fixer
    human_era    written before human_era_end (2021-06-29)
    unknown      everything else, and never read as human

Marks are read from the author and the co-author trailers, never the
committer, which names whoever applied the commit. Free text is never
searched: in NVIDIA/auto-ontology "cursor" is a database cursor and Cursor is
named in prose about MCP clients, and neither commit was written by Cursor.
"""

from __future__ import annotations

import datetime as dt
import re

import yaml

from .. import paths

LABELS = ("declared_ai", "bot", "human_era", "unknown")

_IDENT = re.compile(r"^\s*(.*?)\s*<([^>]*)>\s*$")
_MERGE_PR = re.compile(r"^Merge pull request #\d+ from [^/\s]+/(\S+)")
_MERGE_BRANCH = re.compile(r"^Merge (?:remote-tracking )?branch '([^']+)'")
_REMOTES = ("origin/", "upstream/")
# what a tool puts before its line: an emoji, a space, a list dash
_LEAD = re.compile(r"^[^\w\[]+")


def load_params(criterion=None) -> dict:
    """The criterion's `ai:` block."""
    with open(criterion or paths.CRITERION, encoding="utf-8") as fh:
        return yaml.safe_load(fh)["ai"]


def _text(v) -> str:
    """A string field, or "" when missing: pandas reads a missing string as NaN."""
    return v if isinstance(v, str) else ""


def _bare(name: str) -> str:
    n = (name or "").strip().lower()
    return n[: -len("[bot]")].strip() if n.endswith("[bot]") else n


def _name_hit(name: str, entries: list[str]) -> str | None:
    """The entry a name is, exactly, ignoring case and a trailing [bot].

    Not a prefix: letting "Claude" match "Claude Opus 5.5" also matched a
    person, Claude Vessaz, on 13 of zappa's 2016 commits. Model-named
    trailers are caught by their e-mail instead.
    """
    n = _bare(name)
    for e in entries:
        if n == e.lower():
            return e
    return None


_NOREPLY = re.compile(r"^(?:\d+\+)?([^@\s]+)@users\.noreply\.github\.com$", re.I)


def _github_login(email: str) -> str | None:
    """The login in a GitHub noreply address (ID+login@users.noreply.github.com), lower-cased."""
    m = _NOREPLY.match((email or "").strip())
    return m.group(1).lower() if m else None


def _identities(row: dict):
    """(source, name, email) for each co-author trailer, then the author."""
    coauthors = row.get("coauthors")
    for c in coauthors if isinstance(coauthors, (list, tuple)) else []:
        m = _IDENT.match(c)
        yield ("coauthor", m.group(1), m.group(2)) if m else ("coauthor", c, "")
    yield "author", _text(row.get("author_name")), _text(row.get("author_email"))


def _merged_branch(subject: str | None) -> str | None:
    subject = _text(subject)
    m = subject and (_MERGE_PR.match(subject) or _MERGE_BRANCH.match(subject))
    if not m:
        return None
    branch = m.group(1).lower()
    for remote in _REMOTES:
        if branch.startswith(remote):
            branch = branch[len(remote):]
    return branch


def find_mark(row: dict, p: dict) -> tuple[str, str] | None:
    """(where, catalogue entry) of the first AI mark on a commit, or None."""
    m = p["marks"]
    emails = {e.lower(): e for e in m["coauthor_or_author_email"]}
    logins = {x.lower(): x for x in m.get("github_logins", [])}
    for source, name, email in _identities(row):
        if email.strip().lower() in emails:
            return source, emails[email.strip().lower()]
        login = _github_login(email)
        if login in logins:
            return source, logins[login]
        hit = _name_hit(name, m["coauthor_or_author_name"])
        if hit:
            return source, hit
    author = _text(row.get("author_name")).strip().lower()
    for suffix in m["author_name_suffix"]:
        if author.endswith(suffix.lower()):
            return "author", suffix
    for line in _text(row.get("message")).splitlines():
        text = _LEAD.sub("", line.strip()).lower()
        for entry in m["lines"]:
            if text.startswith(entry.lower()):
                return "line", entry
    branch = _merged_branch(row.get("via_merge_subject"))
    if branch:
        for prefix in m["merge_branch_prefix"]:
            if branch.startswith(prefix.lower()):
                return "branch", prefix
    return None


def find_bot(row: dict, p: dict) -> tuple[str, str] | None:
    """(where, entry) when the author is automation, or a fixer co-wrote it."""
    b = p["bots"]
    for source, name, _ in _identities(row):
        for fixer in b["rule_based_fixers"]:
            if _bare(name) == fixer.lower():
                return source, fixer
    author = _bare(_text(row.get("author_name")))
    for account in b["accounts"]:
        a = account.lower()
        if author == a or author.startswith(a + "-"):
            return "author", account
    raw = (_text(row.get("author_name")) + " " + _text(row.get("author_email"))).lower()
    if b["any_bracket_bot_login"] and "[bot]" in raw:
        return "author", "[bot]"
    return None


def label(row: dict, p: dict, human_era_end: dt.date | None = None) -> dict:
    """{label, source, entry} for one commit row of either table.

    `human_era_end` overrides the criterion's date, for the sensitivity runs
    at `p["human_era_sensitivity"]`.
    """
    mark = find_mark(row, p)
    if mark:
        return {"label": "declared_ai", "source": mark[0], "entry": mark[1]}
    bot = find_bot(row, p)
    if bot:
        return {"label": "bot", "source": bot[0], "entry": bot[1]}
    end = human_era_end or p["human_era_end"]
    cutoff = dt.datetime(end.year, end.month, end.day, tzinfo=dt.timezone.utc).timestamp()
    if row["author_timestamp"] < cutoff:
        return {"label": "human_era", "source": "date", "entry": None}
    return {"label": "unknown", "source": None, "entry": None}


def merge_label(labels) -> str | None:
    """A merge's code, from the labels of the commits it brought in: one, or mixed."""
    distinct = set(labels)
    if not distinct:
        return None
    return distinct.pop() if len(distinct) == 1 else "mixed"


def changes_py(row: dict) -> bool:
    """Whether a commit changed a .py file: the unit of criterion B6."""
    if "changes_py" in row:
        return bool(row["changes_py"])
    return any(
        row.get(k, 0)
        for k in ("py_files_added", "py_files_modified", "py_files_deleted", "py_files_renamed")
    )
