"""The floor at a past commit must come from the FILE STATE, not the diff.

The bug, found when the floor chain was first persisted to repos.jsonl on
5 Oct 2026: `floor_history` ran `git log -p` and parsed the ADDED lines of
each hunk. For a single-line declaration that mostly works, because the new
line replaces the old. For trove classifiers it does not, because they are a
SET spread over many lines:

    Programming Language :: Python :: 3.9
    Programming Language :: Python :: 3.10
    Programming Language :: Python :: 3.11

A commit that re-sorts that block, or adds one entry, shows only the lines it
touched. Taking the minimum of a PARTIAL set gives a floor that is too low,
and the chain then appears to go backwards. Four of twenty repositories in
the sample showed a decreasing floor; otto-torino/django-baton read

    2024-07-19  3.11
    2025-05-21  3.5     <- a 2025 commit "lowering" the floor to 3.5
    2026-07-01  3.10

which no project did. The fix is to read the whole file at that commit.
"""

import sys, pathlib, datetime as dt

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from sim_miner.corpus.measure import floor_state_at
from sim_miner.corpus.floor import build_timeline, FloorChange

FULL_2023 = """\
[project]
name = "x"
classifiers = [
  "Programming Language :: Python :: 3.9",
  "Programming Language :: Python :: 3.10",
  "Programming Language :: Python :: 3.11",
]
"""

# The same file a commit later, with one line added. A diff would show ONLY
# the 3.8 line, and the floor would read 3.8 either way here -- but if the
# added line were 3.12 the diff would read 3.12 and the file reads 3.8.
ADDS_AN_OLDER_ENTRY = FULL_2023.replace(
    '  "Programming Language :: Python :: 3.9",',
    '  "Programming Language :: Python :: 3.8",\n  "Programming Language :: Python :: 3.9",',
)

ADDS_A_NEWER_ENTRY = FULL_2023.replace(
    '  "Programming Language :: Python :: 3.11",',
    '  "Programming Language :: Python :: 3.11",\n  "Programming Language :: Python :: 3.12",',
)


def test_the_floor_is_the_minimum_of_the_whole_classifier_set():
    change = floor_state_at(FULL_2023, dt.date(2023, 1, 1), "pyproject.toml")
    assert build_timeline([change])[0].floor == (3, 9)


def test_adding_a_newer_classifier_does_not_raise_the_floor():
    # The diff would show only "3.12" and infer a floor of 3.12. The file
    # still lists 3.9, so the floor is still 3.9.
    change = floor_state_at(ADDS_A_NEWER_ENTRY, dt.date(2024, 1, 1), "pyproject.toml")
    assert build_timeline([change])[0].floor == (3, 9)


def test_adding_an_older_classifier_does_lower_the_floor():
    # This one is a real change, and must still be seen.
    change = floor_state_at(ADDS_AN_OLDER_ENTRY, dt.date(2024, 1, 1), "pyproject.toml")
    assert build_timeline([change])[0].floor == (3, 8)


def test_a_declared_requires_python_outranks_the_classifiers():
    text = FULL_2023 + '\nrequires-python = ">=3.10"\n'
    change = floor_state_at(text, dt.date(2024, 1, 1), "pyproject.toml")
    assert change.requires_python == ">=3.10"
    assert build_timeline([change])[0].confidence == "declared"


def test_a_file_with_no_declaration_at_all_yields_no_change():
    assert (
        floor_state_at("[project]\nname = 'x'\n", dt.date(2024, 1, 1), "pyproject.toml")
        is None
    )


def test_the_chain_built_from_file_states_does_not_go_backwards_spuriously():
    # The django-baton shape: a re-sorted classifier block in the middle.
    states = [
        (
            dt.date(2022, 1, 1),
            'classifiers = ["Programming Language :: Python :: 3.6"]',
        ),
        (
            dt.date(2024, 7, 19),
            'classifiers = ["Programming Language :: Python :: 3.11"]',
        ),
        # a commit that only REORDERS; the whole file still says 3.11
        (
            dt.date(2025, 5, 21),
            'classifiers = [\n "Programming Language :: Python :: 3.11",\n]',
        ),
    ]
    changes = [floor_state_at(t, d, "setup.py") for d, t in states]
    keys = [p.floor for p in build_timeline([c for c in changes if c])]
    # Two periods, not three: the 2025 commit only re-sorted, so the floor did
    # not move and build_timeline collapses it into the period already open.
    assert keys == [(3, 6), (3, 11)], keys
    assert all(b >= a for a, b in zip(keys, keys[1:])), "chain must not go backwards"
