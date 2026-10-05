"""Selecting PEPs is what parameterises layer 1.

A PEP set implies a required interpreter floor and a date window. Without that
link, the corpus is selected with no reference to what it is for -- you would
clone repos that could never have used the idioms under study.
"""
import sys, pathlib, datetime as dt
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from miner.peps import load_registry, required_floor, date_window, versions_for

REG = load_registry()


def test_the_registry_maps_peps_to_versions_and_release_dates():
    assert REG[604].python_version == (3, 10)
    assert REG[604].release_date == dt.date(2021, 10, 4)
    assert REG[484].python_version == (3, 5)


def test_required_floor_is_the_highest_version_any_selected_pep_needs():
    # Selecting 484 (3.5) and 695 (3.12) means a repo must reach 3.12 to be
    # able to use the whole set unconditionally.
    assert required_floor([484, 695]) == (3, 12)
    assert required_floor([484, 526]) == (3, 6)


def test_date_window_spans_the_earliest_and_latest_selected_pep():
    lo, hi = date_window([484, 695], years=1)
    assert lo == dt.date(2014, 9, 13)     # PEP 484 release minus a year
    assert hi == dt.date(2024, 10, 2)     # PEP 695 release plus a year


def test_versions_for_groups_the_selection_by_python_version():
    assert versions_for([604, 612, 484]) == {(3, 5): [484], (3, 10): [604, 612]}


def test_an_unknown_pep_is_rejected_rather_than_silently_dropped():
    try:
        required_floor([99999])
    except KeyError as e:
        assert "99999" in str(e)
    else:
        raise AssertionError("should have raised")


from miner.peps import load_index


def test_load_index_gives_the_flat_shape_the_scripts_expect():
    # Replaces data/peps_index.json, which was scraped and had already drifted
    # (PEP 619 Active->Final, 818 3.15->3.16, 825 Draft->Provisional, 7 missing).
    idx = load_index()
    assert idx["604"]["python_version"] == "3.10"
    assert idx["604"]["status"] == "Final"
    assert idx["604"]["title"] == "Allow writing union types as ``X | Y``"
    assert idx["8"]["status"] == "Active"


def test_the_index_is_keyed_by_string_like_the_file_it_replaces():
    idx = load_index()
    assert all(isinstance(k, str) for k in idx)
    assert len(idx) > 740
