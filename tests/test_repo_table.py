"""`repos.jsonl` — one row per repository. The other half of the output.

Layer 1 emits two tables with an explicit foreign key:

    repos.jsonl   one row per repo              key: full_name
    files.jsonl   one row per (file, commit)    key: (full_name, file_path, commit_sha)

The split is not only normalisation. Three things the pipeline already
computes were being thrown away because there was nowhere to put them:

  - the FLOOR CHAIN. build_files reconstructs the whole step function to
    resolve each commit's floor, then discards it. The chain is the gate-lag
    signal: when a project raised its floor, and how long after the release.
  - floor SOURCE and CONFIDENCE, which FloorPeriod carries and nothing wrote.
  - the measured profile for every gated repo. corpus.jsonl holds only the
    ones that survived the cut, so the rest were measured and forgotten.

What does NOT move: the per-file measurements stay at (file, commit) grain
even though 19 of 22 columns are currently constant across a file's commits.
That constancy is an artefact of reading content at HEAD, not a property of
the domain -- read historical blobs and it disappears.
"""

import sys, pathlib, datetime as dt

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from sim_miner.corpus.floor import FloorPeriod
from sim_miner.corpus.repo_table import REPO_COLUMNS, build_repo_row

CAND = {
    "full_name": "o/r",
    "repo_url": "https://github.com/o/r",
    "default_branch": "main",
    "snapshot_date": "2026-10-05",
    "stars": 1200,
    "forks": 90,
    "license": "Apache-2.0",
    "first_commit_date": "2019-03-01",
    "last_commit_date": "2026-09-30",
    "files_per_project": 140,
    "committers_per_project": 23,
    "funnel_stage_admitted": "gates",
}

PROFILE = {
    "files": 120,
    "commit_rows": 420,
    "sloc_total": 9000,
    "sloc_original": 8600,
    "comment_lines": 900,
    "ast_nodes": 40000,
    "parse_failures": 1,
    "parse_failure_rate": 0.0083,
    "comment_ratio": 0.0909,
    "ast_per_sloc": 4.444,
    "test_files": 30,
    "excluded_files": 4,
}

TIMELINE = [
    FloorPeriod(
        dt.date(2019, 3, 1), dt.date(2021, 6, 1), (3, 6), None, "setup.py", "declared"
    ),
    FloorPeriod(
        dt.date(2021, 6, 1), dt.date(2024, 1, 1), (3, 8), None, "setup.py", "declared"
    ),
    FloorPeriod(dt.date(2024, 1, 1), None, (3, 10), None, "pyproject.toml", "declared"),
]


HISTORY = {
    "commits_total": 900,
    "commits_measured": 420,
    "merges": 70,
    "py_lines_added_lifetime": 80000,
    "py_lines_deleted_lifetime": 30000,
    "py_files_added_lifetime": 160,
    "py_files_deleted_lifetime": 40,
    "py_files_at_head": 120,
    "py_files_cumulative": 120,
    "py_files_drift": 0,
}


def _row(timeline=TIMELINE, history=HISTORY, **kw):
    c = dict(CAND, **kw)
    return build_repo_row(
        candidate=c,
        profile=PROFILE,
        timeline=timeline,
        pinned_sha="deadbee",
        observed=("2019-03-04", "2026-09-28"),
        history=history,
    )


def test_history_is_required_so_forgetting_it_cannot_yield_silent_nulls():
    # It was optional, defaulting to {}. The call site then omitted it and
    # every history column wrote out as null across all 20 repos, with
    # nothing failing. A required argument turns that into a TypeError.
    import pytest

    with pytest.raises(TypeError):
        build_repo_row(
            candidate=CAND,
            profile=PROFILE,
            timeline=TIMELINE,
            pinned_sha="deadbee",
            observed=(None, None),
        )


def test_the_history_summary_lands_on_the_row():
    r = _row()
    assert r["commits_total"] == 900 and r["merges"] == 70
    assert r["py_lines_added_lifetime"] == 80000
    assert r["py_files_drift"] == 0


def test_the_row_is_keyed_by_full_name():
    assert _row()["full_name"] == "o/r"


def test_every_declared_column_is_present_and_no_others():
    assert set(_row()) == set(REPO_COLUMNS)


def test_the_row_carries_the_api_metadata_the_file_table_does_not():
    r = _row()
    assert r["stars"] == 1200 and r["license"] == "Apache-2.0"
    assert r["committers_per_project"] == 23


def test_the_row_carries_the_measured_profile():
    r = _row()
    assert r["sloc_total"] == 9000 and r["sloc_original"] == 8600
    assert r["files"] == 120 and r["commit_rows"] == 420


def test_the_floor_chain_is_persisted_with_dates_and_provenance():
    chain = _row()["floor_chain"]
    assert [c["version"] for c in chain] == ["3.6", "3.8", "3.10"]
    assert [c["from"] for c in chain] == ["2019-03-01", "2021-06-01", "2024-01-01"]
    assert chain[0]["source"] == "setup.py"
    assert chain[-1]["source"] == "pyproject.toml"
    assert all(c["confidence"] == "declared" for c in chain)


def test_every_floor_in_the_chain_carries_its_order_preserving_key():
    # Same contract as the file table: the string is for reading, the key is
    # for comparing, because "3.10" < "3.6" as a string.
    chain = _row()["floor_chain"]
    assert [c["key"] for c in chain] == [3006, 3008, 3010]
    assert chain[0]["key"] < chain[-1]["key"]
    assert chain[0]["version"] > chain[-1]["version"]  # the string is wrong


def test_the_span_summarises_the_chain_for_a_quick_scan():
    r = _row()
    assert r["floor_first"] == "3.6" and r["floor_first_key"] == 3006
    assert r["floor_last"] == "3.10" and r["floor_last_key"] == 3010
    assert r["n_floor_changes"] == 3


def test_a_floor_that_ended_before_the_pin_is_not_the_last_floor():
    # Under B4 a floor ends when its source is deleted or stops declaring one.
    # The chain keeps the ended floor with its end date, but floor_last is the
    # floor at the pin, and there is none. Taking the chain's last entry named
    # an ended floor in 6 of 188 repos after the 28 Oct re-run.
    ended = TIMELINE[:2] + [
        FloorPeriod(dt.date(2024, 1, 1), None, None, None, "setup.py", "declared")
    ]
    r = _row(timeline=ended)
    assert [c["version"] for c in r["floor_chain"]] == ["3.6", "3.8"]
    assert r["floor_chain"][-1]["to"] == "2024-01-01"
    assert r["floor_last"] is None and r["floor_last_key"] is None
    assert r["floor_first"] == "3.6"


def test_a_repo_that_declares_no_floor_says_so_in_every_floor_column():
    # 9 of 20 repos in the 5 Oct 2026 audit. Null, never a default: a floor of
    # 0 would make every idiom eligible and manufacture adoption.
    r = _row(timeline=[])
    assert r["floor_chain"] == []
    assert r["floor_first"] is None and r["floor_first_key"] is None
    assert r["floor_last"] is None and r["floor_last_key"] is None
    assert r["n_floor_changes"] == 0
    assert r["eligibility_testable"] is False


def test_a_repo_with_a_floor_is_marked_eligibility_testable():
    assert _row()["eligibility_testable"] is True


def test_the_observed_window_is_what_was_walked_not_what_the_api_claimed():
    # The API's created_at/pushed_at describe the repo; these describe the
    # commits this run actually read, which --max-commits can cut short.
    r = _row()
    assert r["first_commit_date"] == "2019-03-01"  # API
    assert r["first_commit_observed"] == "2019-03-04"  # what we walked
    assert r["last_commit_observed"] == "2026-09-28"


def test_the_pinned_sha_is_recorded_so_the_measurement_is_reproducible():
    assert _row()["commit_sha"] == "deadbee"


def test_no_column_can_see_whether_an_idiom_is_present():
    # Standing rule 3, on the repo table too.
    forbidden = {"idiom", "adoption", "modern", "legacy", "coverage", "pep"}
    for c in REPO_COLUMNS:
        assert not any(f in c.lower() for f in forbidden), c
