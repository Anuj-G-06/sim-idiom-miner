"""One row per file — the grain layer 1 hands to detection.

Detection enriches each row into code-block rows, so every column here must be
computable without knowing whether an idiom is present.
"""

import sys, pathlib, datetime as dt

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from sim_miner.corpus.file_table import build_file_row, FILE_COLUMNS

SRC = """\
from __future__ import annotations

def greet(name: str) -> str:
    # say hello
    return f"hi {name}"
"""


def _row(path="src/pkg/greet.py", content=SRC, floor=(3, 10)):
    return build_file_row(
        full_name="o/r",
        commit_sha="abc1234",
        author_date=dt.date(2024, 5, 1),
        file_path=path,
        content=content,
        floor_at_commit=floor,
    )


def test_the_row_identifies_the_file_within_its_repo():
    r = _row()
    assert r["full_name"] == "o/r"
    assert r["file_path"] == "src/pkg/greet.py"  # relative, no leading slash
    assert r["commit_sha"] == "abc1234"
    assert r["author_date"] == "2024-05-01"


def test_the_row_carries_the_size_and_shape_metrics():
    r = _row()
    assert r["loc"] == 5 and r["sloc"] == 3 and r["comment_lines"] == 1
    assert r["chars"] > 0
    assert r["parses"] and r["functions"] == 1


def test_the_row_carries_what_matching_and_eligibility_need():
    r = _row()
    assert r["identifier_literal_tokens"] > 0
    assert r["future_imports"] == ["annotations"]
    assert r["content_sha256"]  # identity, for the matching layer
    assert r["python_floor_at_commit"] == "3.10"  # for humans reading the table
    assert r["python_floor_key"] == 3010  # for anything that COMPARES


def test_the_floor_key_orders_correctly_where_the_string_does_not():
    # The 5 Oct 2026 audit bug. The string column is kept because it is what a
    # person reads, but it must never be what a consumer sorts on.
    lo = _row(floor=(3, 5))
    hi = _row(floor=(3, 10))
    assert (
        lo["python_floor_at_commit"] > hi["python_floor_at_commit"]
    )  # WRONG, as strings
    assert lo["python_floor_key"] < hi["python_floor_key"]  # right, as keys


def test_an_undeclared_floor_is_null_in_both_columns_not_zero():
    # Absent is not permissive. A floor of 0 would make every idiom eligible.
    r = _row(floor=None)
    assert r["python_floor_at_commit"] is None
    assert r["python_floor_key"] is None


def test_the_row_marks_code_that_is_not_the_project_s_own():
    assert _row(path="tests/test_x.py")["is_test"]
    assert _row(path="src/_vendor/req/api.py")["is_vendored"]
    assert _row(path="gen/thing_pb2.py")["is_generated"]


def test_every_declared_column_is_present_on_every_row():
    # The schema is the contract with detection; a missing key breaks the join
    # silently rather than loudly.
    assert set(_row()) == set(FILE_COLUMNS)


def test_an_unparseable_file_still_produces_a_row():
    # Python 2 under a 3.x parser. Dropping the row would make the oldest
    # cohort silently thinner; parses=False keeps it visible.
    r = _row(content="print 'hello'\n")
    assert not r["parses"]
    assert r["loc"] == 1


from sim_miner.corpus.file_table import parse_last_touch

# `git log --format=@@@%H%x09%aI --name-only`, newest first
GIT_LOG = """\
@@@aaaa111\t2026-03-02T10:00:00+00:00
src/pkg/core.py
README.md

@@@bbbb222\t2024-07-15T09:30:00+00:00
src/pkg/core.py
src/pkg/old.py

@@@cccc333\t2019-01-08T12:00:00+00:00
src/pkg/old.py
"""


def test_each_file_gets_the_date_of_the_commit_that_last_touched_it():
    # A repo is a timeseries. Stamping every file with the repo's last commit
    # date collapses it, and then the interpreter floor is looked up at the
    # wrong moment for every file except the most recently edited one.
    touch = parse_last_touch(GIT_LOG)
    assert touch["src/pkg/core.py"][1].date() == dt.date(2026, 3, 2)
    assert touch["src/pkg/old.py"][1].date() == dt.date(2024, 7, 15)  # newest wins


def test_the_commit_sha_travels_with_the_date():
    touch = parse_last_touch(GIT_LOG)
    assert touch["src/pkg/core.py"][0] == "aaaa111"
    assert touch["src/pkg/old.py"][0] == "bbbb222"


def test_files_never_touched_are_simply_absent_rather_than_guessed():
    assert "does/not/exist.py" not in parse_last_touch(GIT_LOG)


from sim_miner.corpus.file_table import parse_commit_chain


def test_the_full_chain_keeps_every_commit_that_touched_a_file():
    # The chain IS the timeseries. Keeping only the newest touch answers "what
    # is this file now"; keeping the chain answers "when did this change, and
    # what was the interpreter floor at that moment" -- which is the only way
    # to date a first use or spot one that predates the release.
    chain = parse_commit_chain(GIT_LOG)
    # Full timestamps, not dates: two commits can share a day, and the floor
    # in force can differ between them.
    assert [d.isoformat() for _s, d, _c in chain["src/pkg/old.py"]] == [
        "2024-07-15T09:30:00+00:00",
        "2019-01-08T12:00:00+00:00",
    ]
    assert [s for s, _d, _c in chain["src/pkg/old.py"]] == ["bbbb222", "cccc333"]


def test_the_chain_is_newest_first_so_the_head_is_the_current_state():
    chain = parse_commit_chain(GIT_LOG)
    sha, when, _churn = chain["src/pkg/core.py"][0]
    assert sha == "aaaa111" and when.date() == dt.date(2026, 3, 2)


def test_last_touch_is_just_the_head_of_each_chain():
    chain = parse_commit_chain(GIT_LOG)
    touch = parse_last_touch(GIT_LOG)
    for path, entries in chain.items():
        assert touch[path] == entries[0]


def test_the_file_table_does_not_repeat_what_the_repo_table_holds():
    # full_name is the foreign key into repos.jsonl and carries the join on
    # its own. repo_url is a function of it, and repeating it cost 0.88 MB of
    # a 10.4 MB table -- 8.5% -- to say the same thing 16,151 times.
    r = _row()
    assert "repo_url" not in r
    assert "stars" not in r and "license" not in r


def test_the_commit_chain_keeps_the_TIME_not_just_the_date():
    # git is asked for %aI, a full ISO timestamp, and it was being truncated
    # to 10 characters. The floor is resolved from this value, so throwing
    # the time away made every commit sharing a day with a manifest edit
    # take the new floor -- including the ones made hours before it.
    log = (
        "@@@abc1234\t2023-06-15T09:30:00+02:00\n"
        "pkg/a.py\n"
        "@@@def5678\t2023-06-15T16:00:00+02:00\n"
        "pkg/a.py\n"
    )
    chain = parse_commit_chain(log)
    whens = [w for _sha, w, _c in chain["pkg/a.py"]]
    assert all(isinstance(w, dt.datetime) for w in whens), whens
    assert whens[0] != whens[1]  # same day, different moments
    assert whens[0].hour == 9 and whens[1].hour == 16
    assert all(w.tzinfo is not None for w in whens)


def test_the_chain_walk_includes_merges_or_pr_projects_vanish():
    # havakv/pycox: with --no-merges only 26 of 53 files had any row at all,
    # and the file table stopped in 2021 while the repository ran to 2024 --
    # exactly when the project moved to pull requests. In a PR workflow every
    # change lands VIA a merge, so excluding merges excludes the project.
    # Merges must carry their first-parent diff, which is also what makes the
    # repo timeseries counts exact.
    from sim_miner.corpus.measure import CHAIN_ARGS

    assert "--first-parent" in CHAIN_ARGS
    assert "--diff-merges=first-parent" in CHAIN_ARGS
    assert "--no-merges" not in CHAIN_ARGS


def test_no_cap_truncates_a_file_s_history():
    # --max-chain kept only the newest N commits per file. On a TEMPORAL
    # benchmark that discards the early history where legacy forms live:
    # onnx2tf/__init__.py had 644 commits and kept 20. It was never asked
    # for, had no stated reason, and silently starved the pairing it fed.
    import inspect
    from sim_miner.corpus import measure

    src = inspect.getsource(measure)
    assert "max_chain" not in src, "a per-file history cap is back"
    assert "max-chain" not in src


def test_no_cap_silently_truncates_what_a_repo_contributes():
    # --max-files, --max-commits and max_states were all invented rather
    # than asked for, and none of them ever bound: the worst repo in the
    # corpus had 2,704 files against a 4,000 cap, 7,881 commits against
    # 20,000, 206 floor periods against 400. A limit that never fires buys
    # nothing and silently loses data the day it does. A pathological repo
    # should be slow and visible, not quietly shortened.
    import inspect
    from sim_miner.corpus import measure

    src = inspect.getsource(measure)
    for banned in (
        "max_files",
        "max-files",
        "max_commits",
        "max-commits",
        "max_states",
        "max_chain",
        "max-chain",
    ):
        assert banned not in src, banned


# ------------------------------------------------ analytical columns
def test_the_row_carries_the_complexity_columns():
    r = _row(content="def f(a):\n    if a:\n        return 1\n    return 2\n")
    assert r["cyclomatic"] == 2
    assert r["max_nesting"] >= 1
    assert r["max_function_length"] >= 4


def test_the_row_carries_typing_posture():
    r = _row(content="from typing_extensions import Self\ndef f(x: int) -> str: ...\n")
    assert r["imports_typing_extensions"] is True
    assert r["imports_typing"] is False
    assert r["annotated_functions"] == 1
    assert r["total_params"] == 1 and r["annotated_params"] == 1


def test_the_row_carries_documentation_and_imports():
    r = _row(content='"""mod"""\nimport os\ndef f():\n    """doc"""\n')
    assert r["has_module_docstring"] is True
    assert r["docstring_count"] == 2
    assert r["import_count"] == 1


def test_path_shape_is_recorded():
    assert _row(path="a.py")["path_depth"] == 0
    assert _row(path="src/pkg/sub/mod.py")["path_depth"] == 3
    assert _row(path="pkg/__init__.py")["is_init"] is True
    assert _row(path="pkg/mod.py")["is_init"] is False


def test_an_entrypoint_is_flagged():
    assert (
        _row(content="if __name__ == '__main__':\n    pass\n")["is_entrypoint"] is True
    )
    assert _row(content="x = 1\n")["is_entrypoint"] is False


def test_numerator_columns_never_reach_a_ranking_term():
    # annotated_functions IS PEP 484 adoption. Recording it is the point;
    # selecting on it would guarantee the study's own result.
    from sim_miner.corpus.rank import FINAL_TERMS
    from sim_miner.corpus.file_table import NUMERATOR_COLUMNS

    assert "annotated_functions" in NUMERATOR_COLUMNS
    for t in FINAL_TERMS:
        assert t not in NUMERATOR_COLUMNS, t


# ------------------------------------------------------- per-file churn
def test_the_chain_carries_per_file_churn_not_just_dates():
    # Churn existed only at (repo, commit). Without it per FILE we cannot
    # ask whether actively-edited files adopt idioms sooner, which is the
    # most interesting correlation the corpus design can support.
    log = (
        "@@@abc1234\t2023-06-15T09:30:00+00:00\n"
        ":100644 100644 aaa bbb M\tpkg/a.py\n"
        "12\t3\tpkg/a.py\n"
        "@@@def5678\t2023-06-16T09:30:00+00:00\n"
        ":000000 100644 000 ccc A\tpkg/b.py\n"
        "40\t0\tpkg/b.py\n"
    )
    chain = parse_commit_chain(log)
    ((sha, when, churn),) = chain["pkg/a.py"]
    assert sha == "abc1234"
    assert churn["lines_added"] == 12 and churn["lines_deleted"] == 3
    assert churn["change_kind"] == "M"
    ((_s, _w, c2),) = chain["pkg/b.py"]
    assert c2["change_kind"] == "A" and c2["lines_added"] == 40


def test_a_binary_file_has_no_line_counts():
    log = (
        "@@@abc1234\t2023-06-15T09:30:00+00:00\n"
        ":100644 100644 aaa bbb A\tlogo.png\n"
        "-\t-\tlogo.png\n"
    )
    ((_s, _w, churn),) = parse_commit_chain(log)["logo.png"]
    assert churn["lines_added"] == 0 and churn["lines_deleted"] == 0


def test_a_rename_reports_the_new_path_and_is_marked():
    log = (
        "@@@abc1234\t2023-06-15T09:30:00+00:00\n"
        ":100644 100644 aaa bbb R100\tpkg/old.py\tpkg/new.py\n"
        "0\t0\tpkg/old.py\tpkg/new.py\n"
    )
    chain = parse_commit_chain(log)
    assert "pkg/new.py" in chain
    assert chain["pkg/new.py"][0][2]["change_kind"] == "R"


def test_the_row_carries_file_age_and_how_often_it_has_been_touched():
    import datetime as dt

    born = dt.datetime(2020, 1, 1, tzinfo=dt.timezone.utc)
    now = dt.datetime(2020, 3, 1, tzinfo=dt.timezone.utc)
    r = build_file_row(
        full_name="o/r",
        commit_sha="abc",
        author_date=now,
        file_path="a.py",
        content="x = 1\n",
        floor_at_commit=(3, 10),
        first_seen=born,
        ordinal=4,
        churn={"lines_added": 7, "lines_deleted": 2, "change_kind": "M"},
    )
    assert r["file_age_days"] == 60
    assert r["commit_ordinal"] == 4
    assert r["lines_added"] == 7 and r["change_kind"] == "M"


def test_a_file_at_its_first_commit_is_zero_days_old():
    import datetime as dt

    t = dt.datetime(2020, 1, 1, tzinfo=dt.timezone.utc)
    r = build_file_row(
        full_name="o/r",
        commit_sha="abc",
        author_date=t,
        file_path="a.py",
        content="x = 1\n",
        floor_at_commit=None,
        first_seen=t,
        ordinal=0,
        churn=None,
    )
    assert r["file_age_days"] == 0 and r["commit_ordinal"] == 0
    assert r["lines_added"] == 0 and r["change_kind"] is None


from sim_miner.corpus.file_table import removals

# A deletion, and an earlier rename, as `git log --raw` prints them.
CHANGE_LOG = (
    "@@@cc3\t2024-03-01T10:00:00+00:00\n"
    ":100644 000000 abc1234 0000000 D\tpkg/gone.py\n"
    "@@@bb2\t2023-02-01T10:00:00+00:00\n"
    ":100644 100644 abc1234 def5678 R091\tpkg/old.py\tpkg/new.py\n"
)


def test_a_rename_remembers_the_path_it_came_from():
    # The chain keys a rename by its NEW name, so without this the old path
    # never records that it stopped existing.
    chain = parse_commit_chain(CHANGE_LOG)
    assert chain["pkg/new.py"][0][2]["renamed_from"] == "pkg/old.py"


def test_removals_date_when_each_path_stopped_existing():
    # Rebuilding a repo as it stood at a past commit needs to know when every
    # path left it. Without these events a deleted or renamed-away file stays
    # alive in every later snapshot.
    got = removals("o/r", parse_commit_chain(CHANGE_LOG))
    assert [(r["file_path"], r["how"], r["renamed_to"], r["commit_sha"]) for r in got] == [
        ("pkg/old.py", "renamed", "pkg/new.py", "bb2"),
        ("pkg/gone.py", "deleted", None, "cc3"),
    ]
    assert got[0]["full_name"] == "o/r"
    assert got[0]["author_date"] == "2023-02-01T10:00:00+00:00"


def test_numstat_rename_notation_resolves_to_the_new_path():
    # `--numstat -M` prints a rename as "old => new" or "dir/{a => b}/f.py".
    # Read literally, each became a path of its own: JohnHammond/katana had
    # 80 such phantom paths, and the renamed file lost its churn to them.
    log = (
        "@@@aa1\t2024-01-01T00:00:00+00:00\n"
        ":100644 100644 abc1234 def5678 R090\thook.py\tkatana/hook.py\n"
        ":100644 100644 abc1234 def5678 R100\tunits/binexp/stdin.py\tunits/pwnage/stdin.py\n"
        "3\t1\thook.py => katana/hook.py\n"
        "0\t0\tunits/{binexp => pwnage}/stdin.py\n"
    )
    chain = parse_commit_chain(log)
    assert sorted(chain) == ["katana/hook.py", "units/pwnage/stdin.py"]
    churn = chain["katana/hook.py"][0][2]
    assert (churn["lines_added"], churn["lines_deleted"]) == (3, 1)
    assert churn["renamed_from"] == "hook.py"
