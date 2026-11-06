"""`merged_commits.jsonl`: the commits that reach the main line through a merge.

The file and commit tables walk the main line, each merge carrying the whole
diff of the branch it merged (commit_table.LOG_ARGS). That counts every line
that landed, once. But it credits a branch's work to the merge, whose message
git writes ("Merge pull request #405 from ...") and which never carries a
trailer. The branch's own commits, each with its own author, date and
trailers, were not recorded. In NVIDIA/auto-ontology, 166 of 314 main-line
commits are merges, and they bring in 963 commits.

Criterion B6 labels who wrote each commit (docs/09-ai-authorship.md), so this
table records those commits, raw, one row each, with the main-line merge that
brought it in. They are not measured for idioms: a branch can add code and
remove it again before it merges, so idioms stay counted on what landed.

Mining does not classify. authorship.py reads these rows.
"""

from __future__ import annotations

import datetime as dt

from .commit_table import _COAUTHOR, _is_py

# Record markers long enough that no commit message holds them. Single control bytes were not:
# sipyourdrink-ltd/bernstein has a message containing \x02 and \x03.
_NUL, _START, _END = "\x00", "\x02sim:commit\x1f", "\x03sim:end\x1f"

# Every commit reachable from HEAD, with its parents.
GRAPH_ARGS = ("log", "--format=%H %P", "HEAD")
# The main line, oldest first.
MAIN_ARGS = ("rev-list", "--first-parent", "--reverse", "HEAD")
# Each main-line merge's subject, which names the branch it merged.
SUBJECT_ARGS = ("log", "--first-parent", "--merges", "--format=%H%x00%s", "HEAD")
# Each non-merge commit's fields, then the paths it changed. Rename detection
# reads file contents, which a clone made without them (--filter=blob:none)
# fetches one round trip at a time, so it is off: a renamed file shows as a
# delete and an add, and both paths are listed.
DETAIL_ARGS = (
    "log",
    "--no-merges",
    "--no-renames",
    "--name-only",
    "--format=%x02sim:commit%x1f%H%x00%at%x00%ct%x00%an%x00%ae%x00%cn%x00%ce%x00%B%x03sim:end%x1f",
    "HEAD",
)

MERGED_COLUMNS = (
    # identity: (full_name, commit_sha); via_merge joins repo_commits.commit_sha
    "full_name",
    "commit_sha",
    "via_merge",
    "via_merge_subject",
    # its own dates, not the merge's
    "author_date",
    "author_timestamp",
    "committer_date",
    "committer_timestamp",
    # who, raw
    "author_name",
    "author_email",
    "committer_name",
    "committer_email",
    "subject",
    "message",
    "coauthors",
    # the .py paths it changed; the unit of criterion B6 is a commit with any
    "py_paths",
    "changes_py",
)


def brought_in(main_line: list[str], parents: dict[str, list[str]]) -> dict[str, str]:
    """Each commit a main-line merge brought in, mapped to that merge.

    `main_line` is oldest first. Walking it in order, `seen` holds everything
    reachable from the commit just walked. A merge's first parent is that
    commit, so what its other parents reach and `seen` does not is exactly
    what the merge brought in, octopus merges and branches that merged the
    main line into themselves included.
    """
    seen: set[str] = set()
    via: dict[str, str] = {}
    for c in main_line:
        stack = [p for p in parents.get(c, [])[1:] if p not in seen]
        seen.add(c)
        while stack:
            x = stack.pop()
            if x in seen:
                continue
            seen.add(x)
            via[x] = c
            stack.extend(p for p in parents.get(x, []) if p not in seen)
    return via


def _iso(ts: int) -> str:
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).date().isoformat()


def collect(repo, full_name: str, git) -> list[dict]:
    """One row per non-merge commit a main-line merge brought in, oldest first.

    `git(cwd, *args)` returns stdout, as measure.git does. Four walks over
    the history: the graph, the main line, the merges' subjects, and each
    commit's fields. None reads file contents.
    """
    via = _via(repo, git)
    return _rows(repo, full_name, git, via, only_merged=True) if via else []


def all_commits(repo, full_name: str, git) -> list[dict]:
    """Every non-merge commit reachable from HEAD, oldest first.

    Each is on the main line (`via_merge` None) or came in through a merge,
    so this is the whole population criterion B6 labels.
    """
    return _rows(repo, full_name, git, _via(repo, git), only_merged=False)


def _via(repo, git) -> dict[str, str]:
    parents: dict[str, list[str]] = {}
    for line in git(repo, *GRAPH_ARGS).splitlines():
        shas = line.split()
        if shas:
            parents[shas[0]] = shas[1:]
    return brought_in(git(repo, *MAIN_ARGS).split(), parents)


def _rows(repo, full_name: str, git, via: dict[str, str], only_merged: bool) -> list[dict]:
    subjects = dict(
        line.split(_NUL, 1) for line in git(repo, *SUBJECT_ARGS).splitlines() if _NUL in line
    )
    rows: list[dict] = []
    for chunk in git(repo, *DETAIL_ARGS).split(_START)[1:]:
        head, _, names = chunk.partition(_END)
        sha, at, ct, an, ae, cn, ce, body = head.split(_NUL, 7)
        if only_merged and sha not in via:
            continue
        py = sorted(p for p in names.splitlines() if p.strip() and _is_py(p))
        rows.append(
            {
                "full_name": full_name,
                "commit_sha": sha,
                "via_merge": via.get(sha),
                "via_merge_subject": subjects.get(via.get(sha)),
                "author_date": _iso(int(at)),
                "author_timestamp": int(at),
                "committer_date": _iso(int(ct)),
                "committer_timestamp": int(ct),
                "author_name": an,
                "author_email": ae,
                "committer_name": cn,
                "committer_email": ce,
                "subject": body.split("\n", 1)[0].strip(),
                "message": body,
                "coauthors": [m.strip() for m in _COAUTHOR.findall(body)],
                "py_paths": py,
                "changes_py": bool(py),
            }
        )
    rows.sort(key=lambda r: (r["committer_timestamp"], r["author_timestamp"]))
    return rows
