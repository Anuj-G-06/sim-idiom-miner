"""Lines and files each commit changed, for the authorship model's inputs (docs/09, tier 3).

One `git log --raw --numstat` over every non-merge commit reachable from HEAD.
Line counts need file contents, so a clone made without them has to be
backfilled first (content.backfill). Renames are not detected, as in
merged_commits.py, so a moved file counts as a delete and an add.

Mining does not classify: these are raw counts. The model reads them.
"""

from __future__ import annotations

import re

from .commit_table import _is_py

_START = "\x02"
ARGS = ("log", "--no-merges", "--no-renames", "--raw", "--numstat", "--format=%x02%H", "HEAD")
# A test file by its path, the convention pytest and unittest both follow.
_TEST = re.compile(r"(^|/)(tests?/|test_[^/]*\.py$|[^/]*_test\.py$)")


def _zero() -> dict:
    return {
        "files_changed": 0, "files_added": 0, "files_deleted": 0, "lines_added": 0, "lines_deleted": 0,
        "py_files_changed": 0, "py_lines_added": 0, "py_lines_deleted": 0, "test_files_changed": 0,
        "binary_files_changed": 0,
    }


def churn(repo, git) -> dict[str, dict]:
    """{commit_sha: counts} for every non-merge commit reachable from HEAD."""
    out: dict[str, dict] = {}
    for chunk in git(repo, *ARGS).split(_START)[1:]:
        lines = chunk.splitlines()
        sha, c = lines[0].strip(), _zero()
        for line in lines[1:]:
            if line.startswith(":"):  # --raw: ":old new oldsha newsha STATUS\tpath"
                status = line.split("\t", 1)[0].split()[-1][:1]
                c["files_added"] += status == "A"
                c["files_deleted"] += status == "D"
                continue
            parts = line.split("\t")
            if len(parts) != 3:
                continue
            added, deleted, path = parts
            c["files_changed"] += 1
            c["test_files_changed"] += bool(_TEST.search(path))
            if added == "-":  # numstat marks a binary file with dashes
                c["binary_files_changed"] += 1
                continue
            c["lines_added"] += int(added)
            c["lines_deleted"] += int(deleted)
            if _is_py(path):
                c["py_files_changed"] += 1
                c["py_lines_added"] += int(added)
                c["py_lines_deleted"] += int(deleted)
        out[sha] = c
    return out
