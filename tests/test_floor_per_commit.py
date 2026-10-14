"""The floor must resolve per COMMIT, not per day.

`floor_history` read `--date=short`, so the timeline's boundaries were days
and `floor_at` bisected on a date. Every commit sharing a day with a floor
change therefore took the NEW floor, including the ones made hours before
the manifest was edited. 233 commit rows in the 20-repo sample sit on such
a day.

That matters because the floor is the eligibility gate. A commit judged
against a floor its project had not yet adopted is marked able to use an
idiom that was not yet available to it -- which manufactures adoption at
exactly the boundary where adoption is being measured.

The fix is to carry timestamps end to end. Git has them; only the format
string was throwing them away.
"""

import sys, pathlib, datetime as dt

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from sim_miner.corpus.floor import FloorChange, build_timeline, floor_at

UTC = dt.timezone.utc


def _at(y, m, d, hh=0, mm=0):
    return dt.datetime(y, m, d, hh, mm, tzinfo=UTC)


# One project that raised its floor at 14:00 on a single day.
CHANGES = [
    FloorChange(_at(2021, 1, 1, 9, 0), "setup.py", ">=3.6", []),
    FloorChange(_at(2023, 6, 15, 14, 0), "pyproject.toml", ">=3.10", []),
]


def test_a_commit_hours_before_the_change_keeps_the_old_floor():
    tl = build_timeline(CHANGES)
    assert floor_at(tl, _at(2023, 6, 15, 9, 30)) == (3, 6)


def test_a_commit_after_the_change_takes_the_new_floor():
    tl = build_timeline(CHANGES)
    assert floor_at(tl, _at(2023, 6, 15, 16, 0)) == (3, 10)


def test_the_commit_that_made_the_change_takes_the_new_floor():
    tl = build_timeline(CHANGES)
    assert floor_at(tl, _at(2023, 6, 15, 14, 0)) == (3, 10)


def test_the_same_day_now_yields_two_different_floors():
    # The whole point. Under day granularity both of these returned 3.10.
    tl = build_timeline(CHANGES)
    before = floor_at(tl, _at(2023, 6, 15, 1, 0))
    after = floor_at(tl, _at(2023, 6, 15, 23, 0))
    assert before == (3, 6) and after == (3, 10)


def test_a_commit_before_any_declaration_has_no_floor():
    tl = build_timeline(CHANGES)
    assert floor_at(tl, _at(2020, 12, 31, 23, 59)) is None


def test_periods_carry_timestamps_not_dates():
    tl = build_timeline(CHANGES)
    assert isinstance(tl[0].effective_from, dt.datetime)
    assert tl[0].effective_from.tzinfo is not None
    assert tl[0].effective_to == _at(2023, 6, 15, 14, 0)
    assert tl[-1].effective_to is None


def test_two_changes_in_one_day_are_two_periods_not_one():
    changes = [
        FloorChange(_at(2024, 3, 1, 8, 0), "setup.py", ">=3.8", []),
        FloorChange(_at(2024, 3, 1, 17, 0), "setup.py", ">=3.11", []),
    ]
    tl = build_timeline(changes)
    assert len(tl) == 2
    assert floor_at(tl, _at(2024, 3, 1, 12, 0)) == (3, 8)
    assert floor_at(tl, _at(2024, 3, 1, 18, 0)) == (3, 11)


def test_changes_arriving_out_of_order_are_sorted_by_timestamp():
    tl = build_timeline(list(reversed(CHANGES)))
    assert floor_at(tl, _at(2022, 1, 1)) == (3, 6)
    assert floor_at(tl, _at(2024, 1, 1)) == (3, 10)
