"""Interpreter floor per commit — the step function that drives eligibility.

`requires-python` is a SET expression, not a lower bound. Parsing it as ">=N"
by grabbing the first number is wrong by nine releases on real data.
"""

import sys, pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from sim_miner.corpus.floor import effective_floor


def test_a_plain_lower_bound():
    assert effective_floor(">=3.10", []) == (3, 10)


def test_exclusions_move_the_effective_floor_up():
    # psf/requests v2.27.0, verbatim. Reading this as ">=2.7" would claim the
    # project supports Python 2.7 only; the effective Python-3 floor is 3.6.
    spec = ">=2.7, !=3.0.*, !=3.1.*, !=3.2.*, !=3.3.*, !=3.4.*, !=3.5.*"
    assert effective_floor(spec, []) == (2, 7)  # py2 is genuinely supported
    assert effective_floor(spec, [], python3_only=True) == (3, 6)


def test_classifiers_are_the_only_signal_before_requires_python_existed():
    # requests v2.7.0 (2015) declared no python_requires -- the field did not
    # exist yet. 522 of 738 indexed PEPs predate it too.
    assert effective_floor(None, ["2.6", "2.7", "3.3", "3.4"]) == (2, 6)


def test_versions_compare_as_tuples_not_floats():
    # As a float 3.10 is 3.1, which sorts BELOW 3.5.
    assert effective_floor(None, ["3.9", "3.10", "3.11"]) == (3, 9)
    assert effective_floor(">=3.9", []) < effective_floor(">=3.10", [])


def test_nothing_declared_is_unknown_rather_than_a_guess():
    assert effective_floor(None, []) is None


import datetime as dt
from sim_miner.corpus.floor import FloorChange, build_timeline, floor_at

# psf/requests, read from its own tagged packaging files (verified 2026-09-27)
REQUESTS = [
    FloorChange(dt.date(2015, 5, 3), "setup.py", None, ["2.6", "2.7", "3.3", "3.4"]),
    FloorChange(
        dt.date(2018, 10, 18), "setup.py", ">=2.7", ["2.7", "3.4", "3.5", "3.6", "3.7"]
    ),
    FloorChange(
        dt.date(2022, 6, 9), "setup.py", ">=3.7", ["3.7", "3.8", "3.9", "3.10", "3.11"]
    ),
    FloorChange(
        dt.date(2024, 5, 20),
        "setup.py",
        ">=3.8",
        ["3.8", "3.9", "3.10", "3.11", "3.12"],
    ),
    FloorChange(
        dt.date(2026, 1, 31),
        "pyproject.toml",
        ">=3.10",
        ["3.10", "3.11", "3.12", "3.13", "3.14"],
    ),
]


def test_floor_at_a_date_uses_the_record_in_effect_then():
    tl = build_timeline(REQUESTS)
    assert floor_at(tl, dt.date(2023, 1, 1)) == (3, 7)
    assert floor_at(tl, dt.date(2026, 6, 1)) == (3, 10)


def test_a_commit_before_the_first_record_has_an_unknown_floor():
    tl = build_timeline(REQUESTS)
    assert floor_at(tl, dt.date(2013, 1, 1)) is None


def test_pep604_was_not_usable_in_requests_until_2026():
    # PEP 604 (X | Y) needs 3.10 and shipped 2021-10-04. requests' floor only
    # reached 3.10 on 2026-01-31 -- a gate lag of about 4.3 years during which
    # its absence is impossibility, not refusal.
    tl = build_timeline(REQUESTS)
    assert floor_at(tl, dt.date(2021, 10, 4)) < (3, 10)
    assert floor_at(tl, dt.date(2026, 2, 1)) >= (3, 10)
