"""`repo_commits.jsonl` — one row per (repo, commit).

Everything in this study is time-dependent, and that is the main ingredient
of an evolving benchmark: the question is never "does this repo use the
idiom" but "could it have, and did it, at this moment". So the output has a
grain at which a moment can be addressed directly, at both levels:

    repos.jsonl         one row per repo             what does not change
    repo_commits.jsonl  one row per (repo, commit)   the repo's state, over time
    files.jsonl         one row per (file, commit)   the file's state, over time

The join is `full_name` for the repo and `(full_name, commit_sha)` for the
moment, so a file row, its commit row and its repo row all line up.

One honest limit, stated in the column names. `sloc_touched` and
`py_files_touched` describe the files THAT COMMIT touched, not the whole
repository at that commit. Measuring the latter means reading every tracked
file at every commit -- O(commits x files) blobs rather than O(rows) -- which
is a different and far larger table. These columns are named for what they
actually measure, so nothing downstream mistakes one for the other.
"""
from __future__ import annotations

from collections import defaultdict

from .version import fmt as fmt_version, pack_or_none

COMMIT_COLUMNS = (
    # identity: (full_name, commit_sha) addresses one moment in one repo
    "full_name", "commit_sha", "author_date", "commit_order", "is_head",
    # the interpreter floor AT THIS COMMIT -- the eligibility input
    "python_floor", "python_floor_key",
    # what this commit touched, among the .py files we walked
    "py_files_touched", "sloc_touched", "comment_lines_touched",
    "ast_nodes_touched", "parse_failures", "test_files_touched",
)


def build_commit_rows(full_name: str, file_rows: list[dict],
                      floors: dict, head_sha: str | None) -> list[dict]:
    """Collapse this repo's (file, commit) rows into one row per commit.

    `floors` maps commit_sha -> Version|None, resolved point-in-time by the
    caller. An absent floor stays None: the project declared nothing, so
    eligibility is unknown rather than permissive.
    """
    agg: dict[str, dict] = defaultdict(lambda: {
        "author_date": None, "py_files_touched": 0, "sloc_touched": 0,
        "comment_lines_touched": 0, "ast_nodes_touched": 0,
        "parse_failures": 0, "test_files_touched": 0,
    })
    for r in file_rows:
        a = agg[r["commit_sha"]]
        a["author_date"] = r["author_date"]
        a["py_files_touched"] += 1
        a["sloc_touched"] += r.get("sloc", 0)
        a["comment_lines_touched"] += r.get("comment_lines", 0)
        a["ast_nodes_touched"] += r.get("ast_nodes", 0)
        if not r.get("parses", True):
            a["parse_failures"] += 1
        if r.get("is_test"):
            a["test_files_touched"] += 1

    # Oldest first. The chain read backwards is still a chain, but every
    # consumer of a timeseries expects it to run forwards.
    ordered = sorted(agg.items(), key=lambda kv: (kv[1]["author_date"], kv[0]))

    out = []
    for i, (sha, a) in enumerate(ordered):
        floor = floors.get(sha)
        out.append({
            "full_name": full_name,
            "commit_sha": sha,
            "author_date": a["author_date"],
            "commit_order": i,
            "is_head": sha == head_sha,
            "python_floor": fmt_version(floor) if floor else None,
            "python_floor_key": pack_or_none(floor),
            "py_files_touched": a["py_files_touched"],
            "sloc_touched": a["sloc_touched"],
            "comment_lines_touched": a["comment_lines_touched"],
            "ast_nodes_touched": a["ast_nodes_touched"],
            "parse_failures": a["parse_failures"],
            "test_files_touched": a["test_files_touched"],
        })
    return out
