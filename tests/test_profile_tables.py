"""The notebook's month-end tables, built from per-commit timeline rows.

A month's figure is each repository's state at the end of that month, carried
on until it next changes, the same rule month_deltas applies to the idiom
counts. Getting it wrong would make a repository vanish between commits, or
count twice in a month where its dates run backwards.
"""
import sys
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sim_miner.profile.tables import add_corpus_deltas, corpus_rows, month_ends


def _row(date, files, sloc=0):
    return {"committer_date": date, "author_date": date, "alive_files": files, "alive_sloc": sloc}


def test_a_month_keeps_its_last_state_and_a_date_running_backwards_joins_it():
    rows = [_row("2020-01-05", 1), _row("2020-01-20", 2), _row("2019-12-30", 3), _row("2020-03-01", 4)]
    points = month_ends(rows)
    assert [(mi % 12 + 1, r["alive_files"]) for mi, r in points] == [(1, 3), (3, 4)]


def test_the_corpus_carries_each_repository_until_it_changes():
    deltas = {}
    add_corpus_deltas(month_ends([_row("2020-01-01", 2, 10), _row("2020-03-01", 3, 15)]), deltas)
    add_corpus_deltas(month_ends([_row("2020-02-01", 5, 50)]), deltas)
    assert corpus_rows(deltas) == [("2020-01", 1, 2, 10), ("2020-02", 2, 7, 60),
                                   ("2020-03", 2, 8, 65)]


def test_a_repository_whose_files_are_all_removed_stops_counting():
    deltas = {}
    add_corpus_deltas(month_ends([_row("2020-01-01", 1, 5), _row("2020-02-01", 0, 0)]), deltas)
    assert corpus_rows(deltas) == [("2020-01", 1, 1, 5), ("2020-02", 0, 0, 0)]


def test_pep_use_is_written_where_a_form_appears_or_disappears():
    from sim_miner.profile.tables import form_events

    def row(date, forms):
        return {**_row(date, 1), "runs": {"r": {"status": [0, 0, 0, 0], "forms": forms}}}

    points = month_ends([row("2020-01-05", {"g": [1, 0]}), row("2020-02-01", {"g": [3, 0]}),
                         row("2020-03-01", {"g": [0, 2]}), row("2020-04-01", {})])
    assert form_events(points) == [("2020-01", "r", "g", 1, 0), ("2020-03", "r", "g", 0, 1),
                                   ("2020-04", "r", "g", 0, 0)]
