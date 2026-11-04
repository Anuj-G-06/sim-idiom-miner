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


# Run 1 parsed only ">=" and ">", so every other form read as "no floor" and a
# stale CI floor took over: goauthentik/authentik declares ==3.14.* and was
# given 3.8 (#34). The floor is the lowest minor version the specifier admits.
def test_every_pep440_operator_that_sets_a_lower_bound():
    cases = {"==3.14.*": (3, 14), "==3.12": (3, 12), "==3.11.4": (3, 11), "~=3.8": (3, 8),
             "~=3.12.0": (3, 12), "===3.10": (3, 10), ">=3": (3, 0)}
    assert {s: effective_floor(s, []) for s in cases} == cases


def test_greater_than_admits_the_rest_of_that_line_as_pip_does():
    # pip compares the interpreter's full version, and 3.7.1 > 3.7, so a
    # package declaring ">3.7" installs on 3.7.1 and its code must run there.
    # Reading it as 3.8 set the floor one line too high.
    assert effective_floor("> 3.7", []) == (3, 7)
    assert effective_floor(">2.7, !=3.0.*, !=3.5.*", []) == (2, 7)


def test_a_specifier_pip_cannot_parse_is_still_read_by_its_lower_bound():
    # ">=3.6.*" is not valid PEP 440, but its intent is plain, and reading it
    # as undeclared would drop the project from every allowed figure.
    assert effective_floor(">=3.6.*", []) == (3, 6)


def test_poetry_constraints():
    cases = {"^3.10": (3, 10), "^3.10.0": (3, 10), "^3": (3, 0), "~3.9": (3, 9),
             "~3.9.1": (3, 9), "3.11.*": (3, 11), "3.9": (3, 9),
             ">=3.8,<3.9 || >=3.10": (3, 8)}
    assert {s: effective_floor(s, []) for s in cases} == cases


def test_a_specifier_with_only_an_upper_bound_declares_no_floor():
    assert effective_floor("<4", []) is None
    assert effective_floor("*", []) is None


from sim_miner.corpus.measure import declared_requires_python


def test_poetry_declares_python_as_a_dependency():
    # 6 of the 188 pinned repositories declare their floor only this way.
    text = '[tool.poetry]\nname = "x"\n\n[tool.poetry.dependencies]\npython = "^3.10.0"\nrequests = "^2"\n'
    assert declared_requires_python(text) == "^3.10.0"


def test_requires_python_wins_over_poetry_when_both_are_present():
    text = '[project]\nrequires-python = ">=3.11"\n\n[tool.poetry.dependencies]\npython = "^3.9"\n'
    assert declared_requires_python(text) == ">=3.11"


def test_a_setup_py_constant_is_resolved_and_an_unknown_name_is_undeclared():
    # Sitoi/dailycheckin, vchoutas/smplx and tgbot-collection/YYeTsBot pass
    # python_requires=REQUIRES_PYTHON; run 1 read the name as the specifier.
    resolved = 'REQUIRES_PYTHON = ">=3.6.0"\n\nsetup(\n    name="x",\n    python_requires=REQUIRES_PYTHON,\n)\n'
    assert declared_requires_python(resolved) == ">=3.6.0"
    assert declared_requires_python("setup(\n    python_requires=MIN_PYTHON,\n)\n") is None
