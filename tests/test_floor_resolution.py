"""Resolving one floor when several sources declare one.

The bug this fixes, seen end to end on havakv/pycox:

    2.7 -> 3.7 -> 3.6 -> 3.7 -> 3.6 -> 3.7 -> 3.6 -> 3.8 -> 3.9 -> 3.8 -> 3.9

No project did that. `setup.py` declared the minimum it supports (3.6) while
a workflow declared what it tests on (3.7), and build_timeline merged every
observation into one event stream, so whichever file was edited last set the
floor. Three different claims were being treated as one.

They are not the same claim:

    requires-python     pip REFUSES to install below it -- the code must run
                        there, and that is binding whatever CI does
    trove classifiers   "we claim to support these", unenforced, and stale
                        more often than not
    CI matrix           "we TEST on these", which is a subset of what is
                        supported, not a floor

So the model is per-SOURCE state, read together at each moment, with a
declared floor outranking an inferred one. Among inferred sources the rule
is the MINIMUM, because the asymmetry matters: a floor set too high marks a
file able to use an idiom it could not, which manufactures non-adoption at
exactly the boundary being measured. A floor set too low only loses data.
"""

import sys, pathlib, datetime as dt

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from sim_miner.corpus.floor import FloorChange, build_timeline, floor_at

UTC = dt.timezone.utc


def _at(y, m, d, hh=0):
    return dt.datetime(y, m, d, hh, tzinfo=UTC)


def _declared(when, spec, src="setup.py"):
    return FloorChange(when, src, spec, [])


def _classifiers(when, versions, src="setup.py"):
    return FloorChange(
        when, src, None, ["Programming Language :: Python :: " + v for v in versions]
    )


def _ci(when, versions, src=".github/workflows/test.yml"):
    return FloorChange(when, src, None, list(versions))


def test_a_declared_floor_outranks_a_ci_matrix_at_the_same_moment():
    # The pycox shape. setup.py says the package installs on 3.6; the
    # workflow happens to test 3.7. 3.6 is what the code must run on.
    tl = build_timeline(
        [
            _declared(_at(2019, 7, 1), ">=3.6"),
            _ci(_at(2019, 10, 17), ["3.7", "3.8"]),
        ]
    )
    assert floor_at(tl, _at(2020, 1, 1)) == (3, 6)


def test_the_declared_floor_still_wins_after_ci_changes_again():
    tl = build_timeline(
        [
            _declared(_at(2019, 7, 1), ">=3.6"),
            _ci(_at(2019, 10, 17), ["3.7"]),
            _ci(_at(2019, 12, 17), ["3.9"]),
        ]
    )
    assert floor_at(tl, _at(2020, 6, 1)) == (3, 6)


def test_a_later_declaration_does_replace_an_earlier_one():
    tl = build_timeline(
        [
            _declared(_at(2019, 7, 1), ">=3.6"),
            _declared(_at(2024, 9, 2), ">=3.8"),
        ]
    )
    assert floor_at(tl, _at(2020, 1, 1)) == (3, 6)
    assert floor_at(tl, _at(2025, 1, 1)) == (3, 8)


def test_ci_is_used_only_while_nothing_is_declared():
    tl = build_timeline(
        [
            _ci(_at(2018, 1, 1), ["3.5", "3.6"]),
            _declared(_at(2020, 1, 1), ">=3.8"),
        ]
    )
    assert floor_at(tl, _at(2019, 1, 1)) == (3, 5)  # CI is all there is
    assert floor_at(tl, _at(2021, 1, 1)) == (3, 8)  # now it is declared


def test_two_inferred_sources_resolve_to_the_lower():
    # Conservative on purpose: too high marks a file able to use an idiom it
    # could not, which manufactures non-adoption.
    tl = build_timeline(
        [
            _classifiers(_at(2019, 1, 1), ["3.6", "3.7"]),
            _ci(_at(2019, 2, 1), ["3.8"]),
        ]
    )
    assert floor_at(tl, _at(2020, 1, 1)) == (3, 6)


def test_two_workflows_disagreeing_resolve_to_the_lower():
    tl = build_timeline(
        [
            _ci(_at(2019, 1, 1), ["3.9"], src=".github/workflows/publish.yml"),
            _ci(_at(2019, 1, 2), ["3.8"], src=".github/workflows/test.yml"),
        ]
    )
    assert floor_at(tl, _at(2020, 1, 1)) == (3, 8)


def test_the_pycox_history_no_longer_oscillates():
    # The real sequence, abridged. Every step must be >= the one before it
    # unless a DECLARED floor actually moved down.
    tl = build_timeline(
        [
            _classifiers(_at(2018, 2, 11), ["2.7", "3.5"]),
            _classifiers(_at(2019, 6, 22), ["3.7"]),
            _declared(_at(2019, 7, 1), ">=3.6"),
            _ci(_at(2019, 10, 17), ["3.7"], src=".github/workflows/pythonpackage.yml"),
            _ci(_at(2019, 12, 17), ["3.7"], src=".github/workflows/publish_pypi.yml"),
            _declared(_at(2024, 9, 2), ">=3.8"),
            _ci(_at(2024, 9, 2, 12), ["3.9"], src=".github/workflows/publish_pypi.yml"),
        ]
    )
    # Each step now has a cause. Not monotonic, and that is fine -- the
    # classifiers drop old versions (2.7 -> 3.7), then requires-python
    # appears at 3.6, which is both authoritative and lower. A project
    # really can widen its support, and the chain should say so.
    #
    # What is gone is the CI matrix overwriting the declared floor every
    # time a workflow was edited.
    seen = [p.floor for p in tl if p.floor]
    collapsed = [v for i, v in enumerate(seen) if i == 0 or v != seen[i - 1]]
    assert collapsed == [(2, 7), (3, 7), (3, 6), (3, 8)], collapsed
    assert floor_at(tl, _at(2020, 1, 1)) == (3, 6)  # not the workflow's 3.7
    assert floor_at(tl, _at(2025, 1, 1)) == (3, 8)  # not the workflow's 3.9


def test_the_period_reports_which_source_decided_it():
    tl = build_timeline(
        [
            _ci(_at(2018, 1, 1), ["3.5"]),
            _declared(_at(2020, 1, 1), ">=3.8"),
        ]
    )
    early = [p for p in tl if p.effective_from <= _at(2019, 1, 1)][-1]
    late = [p for p in tl if p.effective_from <= _at(2021, 1, 1)][-1]
    assert early.confidence == "inferred_from_ci"
    assert late.confidence == "declared"
    assert late.source_file == "setup.py"


def test_consecutive_periods_with_the_same_floor_are_collapsed():
    # Three observations, one floor: one period, not three.
    tl = build_timeline(
        [
            _declared(_at(2019, 1, 1), ">=3.6"),
            _declared(_at(2019, 6, 1), ">=3.6"),
            _declared(_at(2020, 1, 1), ">=3.6"),
        ]
    )
    assert len([p for p in tl if p.floor]) == 1


def test_a_source_that_stops_declaring_stops_counting():
    # setup.py drops its requires-python; CI is then all that remains.
    tl = build_timeline(
        [
            _declared(_at(2019, 1, 1), ">=3.8"),
            _ci(_at(2019, 2, 1), ["3.6"]),
            FloorChange(_at(2020, 1, 1), "setup.py", None, []),  # declares nothing now
        ]
    )
    assert floor_at(tl, _at(2019, 6, 1)) == (3, 8)
    assert floor_at(tl, _at(2021, 1, 1)) == (3, 6)


def test_nothing_declared_anywhere_is_still_no_floor():
    assert floor_at(build_timeline([]), _at(2020, 1, 1)) is None
