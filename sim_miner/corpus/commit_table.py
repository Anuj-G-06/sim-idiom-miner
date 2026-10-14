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

import datetime as dt
import re
from collections import defaultdict

from .version import fmt as fmt_version, pack_or_none

# One pass over the history gives identity, timing, message and churn.
# %x00 separates fields, %x01 separates commits; the message goes last
# because it is the only field that can contain anything at all.
#   %H sha  %at author epoch  %ct committer epoch
#   %an/%ae author  %cn/%ce committer  %P parents  %B raw body
LOG_FORMAT = "%H%x00%at%x00%ct%x00%an%x00%ae%x00%cn%x00%ce%x00%P%x00%B%x01"

# Arguments that make `git log` emit, per file, a raw line then a numstat
# line: the first carries the status letter, the second the line counts.
# -M detects renames, so a moved file is not read as a delete plus an add.
#
# --first-parent with --diff-merges=first-parent is what makes the running
# totals EXACT, and it took a wrong implementation to see why. Walking every
# commit while merges show no diff -- git's default -- loses any file added
# or deleted only while resolving a merge: self-critical.pytorch came out at
# 45 .py files against a true 43. Giving merges their first-parent diff
# while walking every commit would then double-count, because the branch
# commits are in the walk too. Walking the mainline only, with each merge
# carrying the whole effect of what it merged, is both complete and
# counted once. Verified against `git ls-files` on three repos: exact.
#
# It also matches the file table, which has always walked --first-parent.
LOG_ARGS = (
    "--reverse",
    "--first-parent",
    "--diff-merges=first-parent",
    "--raw",
    "--numstat",
    "-M",
    "--format=" + LOG_FORMAT,
)

_COAUTHOR = re.compile(r"^\s*Co-authored-by:\s*(.+?)\s*$", re.I | re.M)
_RAW = re.compile(r"^:[0-7]{6} [0-7]{6} [0-9a-f]+ [0-9a-f]+ ([A-Z])(\d*)\t(.*)$")


def _is_py(path: str) -> bool:
    return path.endswith(".py")


def _churn_zero() -> dict:
    return {
        "files_added": 0,
        "files_modified": 0,
        "files_deleted": 0,
        "files_renamed": 0,
        "lines_added": 0,
        "lines_deleted": 0,
        "py_files_added": 0,
        "py_files_modified": 0,
        "py_files_deleted": 0,
        "py_files_renamed": 0,
        "py_lines_added": 0,
        "py_lines_deleted": 0,
    }


def _parse_diff(block: str) -> dict:
    """Fold one commit's --raw + --numstat lines into churn counts."""
    c = _churn_zero()
    for line in block.splitlines():
        if not line.strip():
            continue
        m = _RAW.match(line)
        if m:
            status, _score, paths = m.group(1), m.group(2), m.group(3)
            parts = paths.split("\t")
            path = parts[-1]  # for R/C the new name
            key = {
                "A": "added",
                "M": "modified",
                "D": "deleted",
                "R": "renamed",
                "C": "added",
            }.get(status)
            if key is None:
                continue  # T (typechange), U (unmerged)
            c["files_" + key] += 1
            if _is_py(path):
                c["py_files_" + key] += 1
            continue
        # numstat: <added>\t<deleted>\t<path>, with "-" for binary files
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        add_s, del_s, path = parts[0], parts[1], parts[-1]
        if add_s == "-" or del_s == "-":
            continue  # binary, no line counts exist
        try:
            add, dele = int(add_s), int(del_s)
        except ValueError:
            continue
        c["lines_added"] += add
        c["lines_deleted"] += dele
        if _is_py(path):
            c["py_lines_added"] += add
            c["py_lines_deleted"] += dele
    return c


def parse_commit_log(raw: str) -> list[dict]:
    """Parse `git log` with LOG_ARGS into one dict per commit, oldest first.

    `commit_order` is the position in GIT's ordering, not a sort of the
    dates. The two differ: a rebase or cherry-pick keeps the original author
    date while applying the commit later, so author time answers "when was
    this written" and commit_order answers "where in the history".

    `py_files_total` and `py_lines_net_total` accumulate forward over the
    history, which is what makes the repository's shape over time readable
    straight off the table. Under the first-parent walk in LOG_ARGS a merge
    carries the whole effect of the branch it merged, and that branch's own
    commits are not walked, so nothing is counted twice and nothing is lost.
    """
    # git emits: HEADER \x01 \n DIFF HEADER \x01 \n DIFF ...
    # so splitting on \x01 puts each commit's diff at the FRONT of the next
    # chunk, ahead of the following header. The header cannot be found by
    # line position -- the message is part of it and spans lines -- but diff
    # lines never contain NUL, so the first NUL in a chunk is inside the
    # header, and the line it sits on is where the header starts.
    headers: list[str] = []
    diffs: list[str] = []
    for part in raw.split("\x01"):
        nul = part.find("\x00")
        if nul == -1:
            diffs.append(part)  # trailing diff after the last header
            continue
        start = part.rfind("\n", 0, nul) + 1
        diffs.append(part[:start])
        headers.append(part[start:])
    # diffs[0] precedes the first header and is empty; diffs[i+1] is header i's
    diffs = diffs[1:] + [""] * (len(headers) - len(diffs) + 1)

    out: list[dict] = []
    py_files = 0
    py_lines = 0
    for i, head in enumerate(headers):
        fields = head.split("\x00")
        if len(fields) < 9:
            continue
        sha, at, ct, an, ae, cn, ce, parents, body = fields[:9]
        churn = _parse_diff(diffs[i] if i < len(diffs) else "")
        py_files += churn["py_files_added"] - churn["py_files_deleted"]
        py_lines += churn["py_lines_added"] - churn["py_lines_deleted"]
        try:
            at_i, ct_i = int(at), int(ct)
        except ValueError:
            continue
        row = {
            "commit_sha": sha,
            "commit_order": len(out),
            "is_merge": len(parents.split()) > 1,
            "author_timestamp": at_i,
            "author_date": dt.datetime.fromtimestamp(at_i, dt.timezone.utc)
            .date()
            .isoformat(),
            "committer_timestamp": ct_i,
            "committer_date": dt.datetime.fromtimestamp(ct_i, dt.timezone.utc)
            .date()
            .isoformat(),
            "author_name": an,
            "author_email": ae,
            "committer_name": cn,
            "committer_email": ce,
            "subject": body.split("\n", 1)[0].strip(),
            "message": body,
            "coauthors": [m.strip() for m in _COAUTHOR.findall(body)],
            "py_files_total": py_files,
            "py_lines_net_total": py_lines,
        }
        row.update(churn)
        out.append(row)
    return out


COMMIT_COLUMNS = (
    # identity: (full_name, commit_sha) addresses one moment in one repo
    "full_name",
    "commit_sha",
    "commit_order",
    "is_head",
    "is_merge",
    # timing. The epoch integers are the sortable ones: the dates are
    # day-granular and 70-81% of commits on this corpus share a day with
    # another, so dates alone give no total order. Author and committer
    # differ whenever history was rebased -- 38% of probreg's commits.
    "author_date",
    "author_timestamp",
    "committer_date",
    "committer_timestamp",
    # who. Raw, uninterpreted: whoever builds the human/AI column decides
    # what a bot address or a trailer means. Mining does not classify.
    "author_name",
    "author_email",
    "committer_name",
    "committer_email",
    "subject",
    "message",
    "coauthors",
    # the interpreter floor AT THIS COMMIT -- the eligibility input
    "python_floor",
    "python_floor_key",
    # CHURN: what this commit did, to anything
    "files_added",
    "files_modified",
    "files_deleted",
    "files_renamed",
    "lines_added",
    "lines_deleted",
    # the same, Python only
    "py_files_added",
    "py_files_modified",
    "py_files_deleted",
    "py_files_renamed",
    "py_lines_added",
    "py_lines_deleted",
    # running totals, so the repository's shape over time reads off the table
    "py_files_total",
    "py_lines_net_total",
    # what we MEASURED at this commit, among the .py files walked. Zero for
    # a commit that touched no Python, or one outside the measured window --
    # `measured` says which, so an unmeasured commit is never read as empty.
    "measured",
    "py_files_touched",
    "sloc_touched",
    "comment_lines_touched",
    "ast_nodes_touched",
    "parse_failures",
    "test_files_touched",
)


def build_commit_rows(
    full_name: str,
    file_rows: list[dict],
    floor_fn,
    head_sha: str | None,
    log_rows: list[dict],
) -> list[dict]:
    """One row per commit in the repo's history, oldest first.

    EVERY commit, not only the ones that touched Python. The churn columns
    are meaningful either way, and the running totals are only correct if
    nothing is skipped -- a history with gaps in it cannot be accumulated.
    `measured` marks the commits we also built file rows for, so a commit
    that simply touched no Python is never mistaken for one we did not look
    at.

    `floor_fn` resolves a TIMESTAMP to the floor in effect at that moment;
    `log_rows` is parse_commit_log output, which already carries the churn
    and the order.
    """
    seen: dict[str, dict] = defaultdict(
        lambda: {
            "py_files_touched": 0,
            "sloc_touched": 0,
            "comment_lines_touched": 0,
            "ast_nodes_touched": 0,
            "parse_failures": 0,
            "test_files_touched": 0,
        }
    )
    for r in file_rows:
        a = seen[r["commit_sha"]]
        a["py_files_touched"] += 1
        a["sloc_touched"] += r.get("sloc", 0)
        a["comment_lines_touched"] += r.get("comment_lines", 0)
        a["ast_nodes_touched"] += r.get("ast_nodes", 0)
        if not r.get("parses", True):
            a["parse_failures"] += 1
        if r.get("is_test"):
            a["test_files_touched"] += 1

    out = []
    for lr in log_rows:
        sha = lr["commit_sha"]
        # The commit's own moment, not its day. Two commits on the day a
        # manifest was edited sit either side of it and must not both take
        # the new floor.
        floor = floor_fn(
            dt.datetime.fromtimestamp(lr["author_timestamp"], dt.timezone.utc)
        )
        row = dict(lr)
        row["full_name"] = full_name
        row["is_head"] = sha == head_sha
        row["python_floor"] = fmt_version(floor) if floor else None
        row["python_floor_key"] = pack_or_none(floor)
        row["measured"] = sha in seen
        row.update(
            seen[sha]
            if sha in seen
            else {
                "py_files_touched": 0,
                "sloc_touched": 0,
                "comment_lines_touched": 0,
                "ast_nodes_touched": 0,
                "parse_failures": 0,
                "test_files_touched": 0,
            }
        )
        out.append({k: row.get(k) for k in COMMIT_COLUMNS})
    return out
