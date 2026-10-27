"""Run 1's two analyses: the repository at each commit, and over its whole life.

docs/08-run-1.md fixes the definitions these tests hold the code to.
"""
import sys
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sim_miner.profile.timeline import AHEAD, LEGACY, MODERN, NO_FLOOR, RuleMeta, rebuild, status

# One rule per status case: a form modern from 3.6, and one superseded at 3.9.
META = {"run": {
    "fstring": RuleMeta("f-strings", "498", 3006, None),
    "typing-list": RuleMeta("generics", "585", 3005, 3009),
}}


def _commit(order, sha, floor, total):
    return {"commit_sha": sha, "commit_order": order, "author_date": "2020-01-%02d" % (order + 1),
            "committer_date": "2020-01-%02d" % (order + 1), "python_floor": None,
            "python_floor_key": floor, "py_files_total": total}


def _file(sha, path, sloc=10, pinned=True):
    return {"commit_sha": sha, "file_path": path, "sloc": sloc, "parses": True,
            "is_test": False, "is_vendored": False, "is_generated": False,
            "in_pinned_tree": pinned}


# c0: no .py yet. c1: add a.py. c2: add b.py, floor 3.8. c3: edit a.py.
# c4: rename a.py -> c.py. c5: delete b.py, floor 3.10.
COMMITS = [_commit(0, "c0", None, 0), _commit(1, "c1", None, 1), _commit(2, "c2", 3008, 2),
           _commit(3, "c3", 3008, 2), _commit(4, "c4", 3008, 2), _commit(5, "c5", 3010, 1)]
FILES = [_file("c1", "a.py", pinned=False), _file("c2", "b.py", pinned=False),
         _file("c3", "a.py", pinned=False), _file("c4", "c.py")]
REMOVALS = [{"commit_sha": "c4", "file_path": "a.py"}, {"commit_sha": "c5", "file_path": "b.py"}]
HITS = {("c1", "a.py"): {"run": {"fstring": 1}},
        ("c2", "b.py"): {"run": {"typing-list": 2}},
        ("c3", "a.py"): {"run": {"fstring": 3}},
        ("c4", "c.py"): {"run": {"fstring": 3, "typing-list": 1}}}


def _timeline():
    rows, life = rebuild("o/r", COMMITS, FILES, REMOVALS, HITS, META)
    return {r["commit_sha"]: r for r in rows}, life


def test_a_row_is_written_only_where_the_alive_state_changed():
    by_sha, _ = _timeline()
    assert sorted(by_sha) == ["c1", "c2", "c3", "c4", "c5"]


def test_alive_files_follow_adds_edits_renames_and_deletes():
    by_sha, _ = _timeline()
    assert [by_sha[s]["alive_files"] for s in ("c1", "c2", "c3", "c4", "c5")] == [1, 2, 2, 2, 1]


def test_an_edit_replaces_the_files_earlier_hits_rather_than_adding_to_them():
    by_sha, _ = _timeline()
    assert by_sha["c3"]["runs"]["run"]["hits"] == 3 + 2      # a.py now 3, b.py 2
    assert by_sha["c4"]["runs"]["run"]["hits"] == 3 + 1 + 2  # c.py replaces a.py


def test_each_hit_is_judged_against_the_floor_in_force_at_that_commit():
    by_sha, _ = _timeline()
    # c1 has no floor; at c3 the floor is 3.8, so typing.List is still modern;
    # at c5 the floor is 3.10, so the same form has become legacy.
    assert by_sha["c1"]["runs"]["run"]["status"] == [0, 0, 0, 1]
    assert by_sha["c3"]["runs"]["run"]["idioms"]["generics"] == [2, 0, 0, 0]
    assert by_sha["c5"]["runs"]["run"]["idioms"]["generics"] == [0, 1, 0, 0]


def test_status_covers_modern_legacy_ahead_and_no_floor():
    m = META["run"]["typing-list"]
    assert [status(m, f) for f in (3008, 3009, 3004, None)] == [MODERN, LEGACY, AHEAD, NO_FLOOR]


def test_rows_keep_measures_running_count_for_comparison_only():
    # py_files_total over-counts where a file changes only inside a merge
    # (60 of 152 commits on sysidentpy, against git ls-tree), so it is carried
    # for comparison and the rebuild is verified against ls-tree instead.
    by_sha, _ = _timeline()
    assert [by_sha[s]["py_files_total"] for s in ("c1", "c5")] == [1, 1]


def test_throughout_records_when_each_idiom_was_first_and_last_alive():
    _, life = _timeline()
    g = life["runs"]["run"]["idioms"]["generics"]
    assert (g["first_sha"], g["peak_hits"], g["at_pin"]) == ("c2", 3, [0, 1, 0, 0])
    assert life["runs"]["run"]["idioms_at_pin"] == 2
    assert life["paths_ever"] == 3 and life["removals"] == 2


from collections import defaultdict

from sim_miner.profile.run import month_deltas, monthly_rows


def _row(date, alive, idioms):
    return {"author_date": date, "committer_date": date, "alive_files": alive,
            "runs": {"run": {"idioms": idioms}}}


def test_a_repository_counts_in_every_month_until_its_state_changes():
    # Jan: modern only. Mar: legacy appears. No commit in Feb or after Mar,
    # so Feb repeats Jan and the state at the end of Mar runs to the series end.
    deltas = defaultdict(int)
    month_deltas([_row("2020-01-05", 1, {"g": [1, 0, 0, 0]}),
                  _row("2020-03-09", 1, {"g": [1, 2, 0, 0]})], deltas)
    month_deltas([_row("2020-04-01", 1, {})], deltas)  # a second repo, to extend the series
    got = {r["month"]: r["idioms"].get("g") for r in monthly_rows(deltas, ["run"])}
    assert got == {"2020-01": [1, 0, 0, 0, 1], "2020-02": [1, 0, 0, 0, 1],
                   "2020-03": [1, 1, 0, 0, 1], "2020-04": [1, 1, 0, 0, 1]}


def test_rows_handed_to_emit_are_the_rows_otherwise_returned():
    # Streamed so a 72,110-commit history need not sit in memory: zulip's
    # timeline rows are about 20 KB each once loaded.
    kept, life = rebuild("o/r", COMMITS, FILES, REMOVALS, HITS, META)
    seen = []
    none, streamed = rebuild("o/r", COMMITS, FILES, REMOVALS, HITS, META, emit=seen.append)
    assert seen == kept and none == []
    assert streamed == life


def test_month_points_fed_a_row_at_a_time_match_month_deltas():
    from sim_miner.profile.run import MonthPoints
    rows = [_row("2020-01-05", 1, {"g": [1, 0, 0, 0]}), _row("2020-03-01", 1, {"g": [0, 1, 0, 0]})]
    a, b = defaultdict(int), defaultdict(int)
    month_deltas(rows, a)
    points = MonthPoints()
    for r in rows:
        points.add(r)
    points.into(b)
    assert a == b


def test_hits_are_split_by_whether_their_rule_matches_the_new_or_the_old_form():
    # "Used" in the paper's figures means a PEP's new form is in the code. A
    # hit's status cannot say that: an old form judged at a floor below the PEP
    # is modern too. A rule matching neither form stays out of the split.
    meta = {"run": {
        "fstring": RuleMeta("f-strings", "498", 3006, None, "new"),
        "str-format": RuleMeta("f-strings", "498", 3000, 3006, "old"),
        "odd": RuleMeta("f-strings", "498", 3005, None, "other"),
    }}
    hits = {("c1", "a.py"): {"run": {"fstring": 2, "str-format": 1, "odd": 5}}}
    rows, _ = rebuild("o/r", COMMITS, [_file("c1", "a.py")], [], hits, meta)
    assert rows[0]["runs"]["run"]["forms"] == {"f-strings": [2, 1]}


def test_a_rules_form_is_read_against_the_idiom_catalogue(tmp_path):
    import json
    from sim_miner.profile.run import load_meta
    folder = tmp_path / "rules" / "runA" / "3.15"
    folder.mkdir(parents=True)

    def rule(name, modern, legacy=None):
        m = {"idiom_id": "fstring", "pep": "498", "modern_from": modern}
        if legacy:
            m["legacy_from"] = legacy
        (folder / (name + ".yml")).write_text(json.dumps(
            {"id": name, "language": "python", "metadata": m, "rule": {"kind": "string"}}),
            encoding="utf-8")

    rule("new", "3.6")
    rule("old", "3.0", "3.6")
    rule("odd", "3.5")
    catalogue = tmp_path / "idioms"
    catalogue.mkdir()
    (catalogue / "static.json").write_text(json.dumps(
        [{"idiom_id": "fstring", "pep": 498, "introduced_in": "3.6"}]), encoding="utf-8")
    meta, _ = load_meta(tmp_path / "rules", catalogue)
    assert {k: m.form for k, m in meta["runA"].items()} == {"new": "new", "old": "old", "odd": "other"}
