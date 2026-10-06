"""`repo_commits.jsonl` — one row per (repo, commit).

Everything here is time-dependent; that is what makes the benchmark
evolving. So the output needs a grain at which a point in time can be
addressed directly, for the repository as well as for the file:

    repos.jsonl         one row per repo             what does not change
    repo_commits.jsonl  one row per (repo, commit)   the repo's state, over time
    files.jsonl         one row per (file, commit)   the file's state, over time

What is deliberately NOT claimed here: `sloc_touched` is the size of the
files THIS COMMIT touched, not the repository's total size at that commit.
Computing the latter means reading every file at every commit, which is a
different and much larger table. The column is named for what it measures.
"""
import sys, pathlib, datetime as dt

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from miner.commits import COMMIT_COLUMNS, build_commit_rows


def _f(path, sha, date, sloc=100, ast=400, parses=True):
    return {"full_name": "o/r", "file_path": path, "commit_sha": sha,
            "author_date": date, "sloc": sloc, "ast_nodes": ast,
            "parses": parses, "is_test": False}


ROWS = [
    _f("a.py", "c1", "2021-01-05", sloc=100),
    _f("b.py", "c1", "2021-01-05", sloc=50),
    _f("a.py", "c2", "2022-06-01", sloc=140),
    _f("a.py", "c3", "2023-03-09", sloc=160),
]
FLOORS = {"c1": (3, 6), "c2": (3, 8), "c3": (3, 11)}


def _rows(file_rows=ROWS, head="c3"):
    return build_commit_rows("o/r", file_rows,
                             floors={k: v for k, v in FLOORS.items()}, head_sha=head)


def test_one_row_per_distinct_commit():
    assert [r["commit_sha"] for r in _rows()] == ["c1", "c2", "c3"]


def test_rows_are_ordered_oldest_first():
    assert [r["author_date"] for r in _rows()] == ["2021-01-05", "2022-06-01", "2023-03-09"]


def test_every_declared_column_is_present_and_no_others():
    assert set(_rows()[0]) == set(COMMIT_COLUMNS)


def test_the_commit_carries_the_floor_in_effect_at_that_moment():
    got = {r["commit_sha"]: (r["python_floor"], r["python_floor_key"]) for r in _rows()}
    assert got == {"c1": ("3.6", 3006), "c2": ("3.8", 3008), "c3": ("3.11", 3011)}


def test_a_commit_with_no_declared_floor_is_null_not_zero():
    rows = build_commit_rows("o/r", ROWS, floors={"c1": None, "c2": (3, 8), "c3": (3, 11)},
                             head_sha="c3")
    first = rows[0]
    assert first["python_floor"] is None and first["python_floor_key"] is None


def test_commit_order_is_a_zero_based_index_into_the_walk():
    assert [r["commit_order"] for r in _rows()] == [0, 1, 2]


def test_only_the_head_commit_is_marked_head():
    flags = {r["commit_sha"]: r["is_head"] for r in _rows()}
    assert flags == {"c1": False, "c2": False, "c3": True}


def test_files_touched_counts_the_files_measured_at_that_commit():
    got = {r["commit_sha"]: r["py_files_touched"] for r in _rows()}
    assert got == {"c1": 2, "c2": 1, "c3": 1}


def test_sloc_touched_sums_only_the_files_that_commit_touched():
    # NOT the repository's size at that commit. The name says which.
    got = {r["commit_sha"]: r["sloc_touched"] for r in _rows()}
    assert got == {"c1": 150, "c2": 140, "c3": 160}


def test_the_same_file_at_two_commits_contributes_its_own_size_each_time():
    # The point of reading blobs per commit: a.py is 100 SLOC at c1 and 140
    # at c2, and each commit row reports what it was THEN.
    rows = _rows()
    assert rows[0]["sloc_touched"] == 150      # a.py 100 + b.py 50
    assert rows[1]["sloc_touched"] == 140      # a.py, grown


def test_parse_failures_are_counted_per_commit():
    rows = build_commit_rows("o/r",
        [_f("a.py", "c1", "2021-01-05"), _f("b.py", "c1", "2021-01-05", parses=False)],
        floors={"c1": (3, 6)}, head_sha="c1")
    assert rows[0]["parse_failures"] == 1


def test_no_column_can_see_whether_an_idiom_is_present():
    forbidden = {"idiom", "adoption", "modern", "legacy", "coverage", "pep"}
    for c in COMMIT_COLUMNS:
        assert not any(f in c.lower() for f in forbidden), c
