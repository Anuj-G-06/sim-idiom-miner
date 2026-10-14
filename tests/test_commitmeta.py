"""What one `git log` pass yields per commit: identity, timing, message, churn.

Three things this covers.

1. TIMING. `author_date` was day-granular, and on this corpus 70-81% of
   commits share a day with another. The table had no total order, and
   `commit_order` was papering over that while being itself derived from
   `sorted(author_date, sha)` -- so it added nothing you could not
   recompute. The row now carries an epoch integer: unambiguous,
   timezone-free, order-preserving.

2. ORDER. Author time is still not apply order. A rebase or cherry-pick
   keeps the original author date while applying the commit later: 5.2% of
   kr8s's commits sit out of author-date order, and 38% of probreg's have
   author != committer date. `commit_order` now comes from git's own
   ordering, so it answers a different question from the timestamp --
   "where in the history" rather than "when was it written".

3. CHURN. Counts alone say nothing about what a repository DID. Per commit:
   files created, modified, deleted and renamed, lines added and removed,
   each split out for Python specifically, plus a running total so the
   repository's size over time can be read off directly.

The message and author fields are captured raw. No classification happens
here -- that is for whoever builds the human/AI column later.
"""

import sys, pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from sim_miner.corpus.commit_table import LOG_FORMAT, parse_commit_log

NUL, REC = "\x00", "\x01"


def _rec(
    sha="abc1234",
    at="1714563725",
    ct="1714570000",
    an="Ada",
    ae="ada@example.org",
    cn="Ada",
    ce="ada@example.org",
    parents="p1",
    body="fix the thing\n",
    diff="",
):
    head = NUL.join([sha, at, ct, an, ae, cn, ce, parents, body]) + REC
    # git terminates every diff line, the last one included, before the next
    # header begins. Without that trailing newline the final numstat line and
    # the following header share a line, and one of them is lost.
    return head + ("\n" + diff + "\n" if diff else "\n")


# git log --raw --numstat emits, per file, a raw line then a numstat line.
def _raw(status, path, old=None):
    if old:
        return ":100644 100644 aaa bbb %s\t%s\t%s" % (status, old, path)
    return ":100644 100644 aaa bbb %s\t%s" % (status, path)


def _num(add, dele, path, old=None):
    return "%s\t%s\t%s" % (add, dele, (old + "\t" + path) if old else path)


def test_the_format_asks_for_every_field_the_parser_reads():
    assert LOG_FORMAT.count("%x00") == 8
    assert LOG_FORMAT.endswith("%x01")


def test_the_walk_is_first_parent_with_merges_showing_their_effect():
    from sim_miner.corpus.commit_table import LOG_ARGS

    # Both flags, or the counts are wrong. Default (merges show nothing)
    # loses files added or deleted only while resolving a merge. Showing
    # merge diffs while walking every commit double-counts the branch.
    assert "--first-parent" in LOG_ARGS
    assert "--diff-merges=first-parent" in LOG_ARGS


# ---------------------------------------------------------------- identity
def test_one_commit_parses_into_its_fields():
    c = parse_commit_log(_rec())[0]
    assert c["commit_sha"] == "abc1234"
    assert c["author_timestamp"] == 1714563725
    assert c["author_date"] == "2024-05-01"
    assert c["author_name"] == "Ada" and c["author_email"] == "ada@example.org"


def test_the_committer_is_kept_separately_from_the_author():
    c = parse_commit_log(_rec(cn="Maintainer", ce="m@example.org"))[0]
    assert c["committer_name"] == "Maintainer"
    assert c["committer_timestamp"] == 1714570000
    assert c["author_timestamp"] != c["committer_timestamp"]


def test_timestamps_are_integers_so_they_sort_as_numbers():
    c = parse_commit_log(_rec(at="1714563725"))[0]
    assert isinstance(c["author_timestamp"], int)
    assert 9 < c["author_timestamp"]  # "9" > "1714563725" as strings


def test_commit_order_is_git_s_own_order_not_a_sort_of_the_dates():
    raw = (
        _rec(sha="c1", at="100") + _rec(sha="c2", at="300") + _rec(sha="c3", at="200")
    )  # authored before c2, applied after
    got = parse_commit_log(raw)
    assert [c["commit_sha"] for c in got] == ["c1", "c2", "c3"]
    assert [c["commit_order"] for c in got] == [0, 1, 2]
    assert got[2]["author_timestamp"] < got[1]["author_timestamp"]


def test_a_merge_is_flagged_by_its_parent_count():
    assert parse_commit_log(_rec(parents="p1"))[0]["is_merge"] is False
    assert parse_commit_log(_rec(parents="p1 p2"))[0]["is_merge"] is True


# ----------------------------------------------------------------- message
def test_the_subject_is_the_first_line_and_the_message_is_kept_whole():
    c = parse_commit_log(_rec(body="add retries\n\nBecause the API flakes.\n"))[0]
    assert c["subject"] == "add retries"
    assert c["message"] == "add retries\n\nBecause the API flakes.\n"


def test_a_message_with_blank_lines_and_bullets_survives_intact():
    body = "feat: x\n\n- one\n- two\n\nSigned-off-by: Bo <bo@example.org>\n"
    assert parse_commit_log(_rec(body=body))[0]["message"] == body


def test_coauthor_trailers_are_pulled_out_verbatim():
    body = "fix\n\nCo-authored-by: Bo <bo@example.org>\nCo-Authored-By: Cy <cy@x.org>\n"
    assert parse_commit_log(_rec(body=body))[0]["coauthors"] == [
        "Bo <bo@example.org>",
        "Cy <cy@x.org>",
    ]


def test_no_coauthors_is_an_empty_list_not_null():
    assert parse_commit_log(_rec())[0]["coauthors"] == []


# ------------------------------------------------------------------- churn
def test_a_commit_that_adds_a_python_file_counts_it_as_created():
    diff = _raw("A", "pkg/new.py") + "\n" + _num(40, 0, "pkg/new.py")
    c = parse_commit_log(_rec(diff=diff))[0]
    assert c["files_added"] == 1 and c["py_files_added"] == 1
    assert c["py_lines_added"] == 40 and c["py_lines_deleted"] == 0


def test_modified_deleted_and_renamed_are_each_their_own_count():
    diff = "\n".join(
        [
            _raw("M", "pkg/a.py"),
            _num(10, 3, "pkg/a.py"),
            _raw("D", "pkg/gone.py"),
            _num(0, 88, "pkg/gone.py"),
            _raw("R100", "pkg/new.py", "pkg/old.py"),
            _num(0, 0, "pkg/new.py", "pkg/old.py"),
        ]
    )
    c = parse_commit_log(_rec(diff=diff))[0]
    assert (c["py_files_modified"], c["py_files_deleted"], c["py_files_renamed"]) == (
        1,
        1,
        1,
    )
    assert c["py_lines_added"] == 10 and c["py_lines_deleted"] == 91


def test_non_python_files_count_in_the_totals_but_not_the_python_split():
    diff = "\n".join(
        [
            _raw("A", "README.md"),
            _num(20, 0, "README.md"),
            _raw("A", "pkg/a.py"),
            _num(5, 0, "pkg/a.py"),
        ]
    )
    c = parse_commit_log(_rec(diff=diff))[0]
    assert c["files_added"] == 2 and c["py_files_added"] == 1
    assert c["lines_added"] == 25 and c["py_lines_added"] == 5


def test_a_binary_file_has_no_line_counts_and_must_not_crash():
    # git writes "-\t-\tpath" for binaries.
    diff = _raw("A", "logo.png") + "\n" + _num("-", "-", "logo.png")
    c = parse_commit_log(_rec(diff=diff))[0]
    assert c["files_added"] == 1
    assert c["lines_added"] == 0 and c["lines_deleted"] == 0


def test_a_commit_touching_nothing_reports_zeros_not_nulls():
    c = parse_commit_log(_rec())[0]
    for k in (
        "files_added",
        "files_modified",
        "files_deleted",
        "files_renamed",
        "lines_added",
        "lines_deleted",
        "py_files_added",
        "py_lines_added",
    ):
        assert c[k] == 0, k


# ------------------------------------------------- the macroscopic running total
def test_the_python_file_count_accumulates_across_the_history():
    raw = (
        _rec(sha="c1", at="100", diff=_raw("A", "a.py") + "\n" + _num(10, 0, "a.py"))
        + _rec(sha="c2", at="200", diff=_raw("A", "b.py") + "\n" + _num(20, 0, "b.py"))
        + _rec(sha="c3", at="300", diff=_raw("D", "a.py") + "\n" + _num(0, 10, "a.py"))
    )
    got = parse_commit_log(raw)
    assert [c["py_files_total"] for c in got] == [1, 2, 1]
    assert [c["py_lines_net_total"] for c in got] == [10, 30, 20]


def test_a_rename_does_not_change_the_running_file_count():
    raw = _rec(sha="c1", diff=_raw("A", "a.py") + "\n" + _num(10, 0, "a.py")) + _rec(
        sha="c2", diff=_raw("R100", "b.py", "a.py") + "\n" + _num(0, 0, "b.py", "a.py")
    )
    assert [c["py_files_total"] for c in parse_commit_log(raw)] == [1, 1]


def test_a_merge_does_not_double_count_the_running_total():
    # git shows no diff for a merge by default, so a merge contributes
    # nothing -- but the running total must carry through it unchanged.
    raw = (
        _rec(sha="c1", diff=_raw("A", "a.py") + "\n" + _num(10, 0, "a.py"))
        + _rec(sha="m1", parents="p1 p2")
        + _rec(sha="c2", diff=_raw("A", "b.py") + "\n" + _num(5, 0, "b.py"))
    )
    got = parse_commit_log(raw)
    assert [c["py_files_total"] for c in got] == [1, 1, 2]
    assert got[1]["is_merge"] is True


def test_an_empty_log_parses_to_nothing():
    assert parse_commit_log("") == []
    assert parse_commit_log("\n") == []
