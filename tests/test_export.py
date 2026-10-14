"""JSONL -> CSV, so the tables can be opened in a spreadsheet.

JSONL is the right wire format -- streamable, one self-describing record per
line, no header to keep in sync. It is the wrong format for looking at. CSV
is the opposite on both counts, so the pipeline writes JSONL and this converts
on demand.

The only interesting part is that two columns are not scalars:

    floor_chain      a list of period dicts  ->  "3.6 > 3.8 > 3.10"
    future_imports   a list of strings       ->  "annotations"

Flattening them has to be lossy in a readable way rather than dumping JSON
into a cell, because the point of the CSV is to be read.
"""

import sys, pathlib, csv, io, json

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from sim_miner.corpus.export import flatten, to_csv

CHAIN = [
    {
        "from": "2019-03-01",
        "to": "2021-06-01",
        "version": "3.6",
        "key": 3006,
        "source": "setup.py",
        "confidence": "declared",
    },
    {
        "from": "2021-06-01",
        "to": None,
        "version": "3.10",
        "key": 3010,
        "source": "pyproject.toml",
        "confidence": "inferred_from_classifiers",
    },
]


def test_a_scalar_passes_through_untouched():
    assert flatten("full_name", "o/r") == "o/r"
    assert flatten("sloc", 120) == 120
    assert flatten("parses", True) is True


def test_none_becomes_an_empty_cell_not_the_word_none():
    # "None" in a CSV reads as a four-character string in every tool that
    # opens it, which is worse than blank.
    assert flatten("python_floor_at_commit", None) == ""


def test_the_floor_chain_flattens_to_a_readable_arrow_string():
    assert flatten("floor_chain", CHAIN) == "3.6 > 3.10"


def test_an_empty_floor_chain_is_an_empty_cell():
    assert flatten("floor_chain", []) == ""


def test_a_list_of_strings_joins_on_a_comma():
    assert (
        flatten("future_imports", ["annotations", "division"])
        == "annotations, division"
    )
    assert flatten("future_imports", []) == ""


def test_the_header_is_the_union_of_keys_in_first_seen_order():
    rows = [{"a": 1, "b": 2}, {"a": 3, "c": 4}]
    out = io.StringIO()
    to_csv(rows, out)
    assert out.getvalue().splitlines()[0] == "a,b,c"


def test_every_row_survives_the_conversion():
    rows = [{"full_name": "o/r", "sloc": i} for i in range(50)]
    out = io.StringIO()
    to_csv(rows, out)
    back = list(csv.DictReader(io.StringIO(out.getvalue())))
    assert len(back) == 50
    assert back[7]["sloc"] == "7"


def test_a_value_containing_a_comma_is_quoted_not_split():
    out = io.StringIO()
    to_csv([{"future_imports": ["annotations", "division"]}], out)
    back = list(csv.DictReader(io.StringIO(out.getvalue())))
    assert back[0]["future_imports"] == "annotations, division"


def test_a_repo_row_round_trips_with_its_chain_readable():
    row = {
        "full_name": "o/r",
        "floor_chain": CHAIN,
        "n_floor_changes": 2,
        "eligibility_testable": True,
        "floor_last_key": 3010,
    }
    out = io.StringIO()
    to_csv([row], out)
    back = list(csv.DictReader(io.StringIO(out.getvalue())))[0]
    assert back["floor_chain"] == "3.6 > 3.10"
    assert back["floor_last_key"] == "3010"  # the sortable key survives
    assert back["eligibility_testable"] == "True"
