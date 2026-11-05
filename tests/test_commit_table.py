"""`repo_commits.jsonl` — one row per (repo, commit), assembled.

The parsing of git's output lives in test_commitmeta.py. This file covers
what `build_commit_rows` adds on top: joining the measured file rows to the
commits, resolving the floor at each moment, and keeping every commit
whether or not it touched Python.

    repos.jsonl         one row per repo             what does not change
    repo_commits.jsonl  one row per (repo, commit)   the repo's state, over time
    files.jsonl         one row per (file, commit)   the file's state, over time

One honest limit, carried in the column names: `sloc_touched` and
`py_files_touched` describe the files THAT COMMIT touched, not the whole
repository at that commit. For the repository's size over time there is
`py_files_total`, accumulated from the churn.
"""

import sys, pathlib, datetime as dt

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from sim_miner.corpus.commit_table import (
    COMMIT_COLUMNS,
    build_commit_rows,
    parse_commit_log,
)

NUL, REC = "\x00", "\x01"


def _log(sha, at, parents="p1", body="msg\n", diff=""):
    head = (
        NUL.join([sha, at, at, "Ada", "a@x.org", "Ada", "a@x.org", parents, body]) + REC
    )
    return head + ("\n" + diff + "\n" if diff else "\n")


def _f(path, sha, date, sloc=100, ast=400, parses=True, test=False):
    return {
        "full_name": "o/r",
        "file_path": path,
        "commit_sha": sha,
        "author_date": date,
        "sloc": sloc,
        "ast_nodes": ast,
        "comment_lines": 10,
        "parses": parses,
        "is_test": test,
    }


# c1 2021-01-05, c2 2022-06-01, c3 2023-03-09
LOG = _log("c1", "1609804800") + _log("c2", "1654041600") + _log("c3", "1678320000")
ROWS = [
    _f("a.py", "c1", "2021-01-05", sloc=100),
    _f("b.py", "c1", "2021-01-05", sloc=50),
    _f("a.py", "c2", "2022-06-01", sloc=140),
    _f("a.py", "c3", "2023-03-09", sloc=160),
]
FLOORS = {"c1": (3, 6), "c2": (3, 8), "c3": (3, 11)}


def _floor_fn(sha):
    # Receives the commit itself: a floor belongs to a first-parent commit's
    # own files, not to a moment (#34, criterion B4).
    return FLOORS.get(sha)


def _rows(file_rows=ROWS, head="c3", log=LOG, floor_fn=_floor_fn):
    return build_commit_rows("o/r", file_rows, floor_fn, head, parse_commit_log(log))


def test_one_row_per_commit_in_the_history():
    assert [r["commit_sha"] for r in _rows()] == ["c1", "c2", "c3"]


def test_rows_are_ordered_oldest_first():
    assert [r["author_date"] for r in _rows()] == [
        "2021-01-05",
        "2022-06-01",
        "2023-03-09",
    ]


def test_every_declared_column_is_present_and_no_others():
    assert set(_rows()[0]) == set(COMMIT_COLUMNS)


def test_the_commit_carries_the_floor_of_its_own_commit():
    got = {r["commit_sha"]: (r["python_floor"], r["python_floor_key"]) for r in _rows()}
    assert got == {"c1": ("3.6", 3006), "c2": ("3.8", 3008), "c3": ("3.11", 3011)}


def test_a_commit_with_no_declared_floor_is_null_not_zero():
    r = _rows(floor_fn=lambda d: None)[0]
    assert r["python_floor"] is None and r["python_floor_key"] is None


def test_only_the_head_commit_is_marked_head():
    assert {r["commit_sha"]: r["is_head"] for r in _rows()} == {
        "c1": False,
        "c2": False,
        "c3": True,
    }


def test_files_touched_counts_the_files_measured_at_that_commit():
    assert {r["commit_sha"]: r["py_files_touched"] for r in _rows()} == {
        "c1": 2,
        "c2": 1,
        "c3": 1,
    }


def test_sloc_touched_sums_only_the_files_that_commit_touched():
    # NOT the repository's size at that commit. py_files_total is for that.
    assert {r["commit_sha"]: r["sloc_touched"] for r in _rows()} == {
        "c1": 150,
        "c2": 140,
        "c3": 160,
    }


def test_the_same_file_at_two_commits_contributes_its_own_size_each_time():
    # The point of reading blobs per commit: a.py is 100 SLOC at c1 and 140
    # at c2, and each commit row reports what it was THEN.
    rows = _rows()
    assert rows[0]["sloc_touched"] == 150  # a.py 100 + b.py 50
    assert rows[1]["sloc_touched"] == 140  # a.py, grown


def test_parse_failures_are_counted_per_commit():
    rows = _rows(
        file_rows=[
            _f("a.py", "c1", "2021-01-05"),
            _f("b.py", "c1", "2021-01-05", parses=False),
        ]
    )
    assert rows[0]["parse_failures"] == 1


def test_a_commit_we_did_not_measure_is_marked_rather_than_read_as_empty():
    # A commit that touched no Python, or one outside the measured window,
    # has zeros everywhere. Without `measured` that is indistinguishable
    # from a commit we looked at and found nothing in.
    rows = _rows(file_rows=[_f("a.py", "c1", "2021-01-05")])
    by = {r["commit_sha"]: r for r in rows}
    assert by["c1"]["measured"] is True
    assert by["c2"]["measured"] is False
    assert by["c2"]["py_files_touched"] == 0


def test_commits_that_touched_no_python_are_still_kept():
    # The running totals are only correct if nothing is skipped, and churn
    # on non-Python files is still a fact about the repository.
    assert len(_rows(file_rows=[])) == 3


def test_no_column_can_see_whether_an_idiom_is_present():
    forbidden = {"idiom", "adoption", "modern", "legacy", "coverage", "pep"}
    for c in COMMIT_COLUMNS:
        assert not any(f in c.lower() for f in forbidden), c
