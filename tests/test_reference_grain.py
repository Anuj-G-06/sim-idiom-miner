"""The benchmark REFERENCES layer 1's rows; it does not copy them.

An instance is a pointer: (repo, commit, file, line span). Everything else
about that location already exists one join away --

    (full_name, commit_sha, file_path)  ->  files.jsonl
    (full_name, commit_sha)             ->  repo_commits.jsonl

Measured on the first draft, which copied instead: 1.46M rows came to
1,433 MB. Only 29% of that was the matched source. The other 71% was
author_date, author_name, coauthors and commit_subject restated on every
row, plus JSON repeating all 22 key names 1.46 million times.

Copying also lets the copies drift. One row saying a commit was authored
on a date its own commit row disagrees with is a bug with no owner.
"""

import sys, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sim_miner.benchmark.build import INSTANCE_COLUMNS
from sim_miner.evaluation import pair
from sim_miner.evaluation.pairing import PAIRING_COLUMNS


def _inst(commit="c2", side="modern", path="a.py", idiom="union-syntax", ls=10):
    return {
        "full_name": "o/r",
        "commit_sha": commit,
        "file_path": path,
        "pep": 604,
        "idiom_id": idiom,
        "side": side,
        "rule_id": "r",
        "line_start": ls,
        "line_end": ls,
        "col_start": 0,
        "col_end": 10,
        "schema_version": 1,
    }


COMMITS = [
    {
        "full_name": "o/r",
        "commit_sha": c,
        "author_timestamp": i,
        "author_date": "2024-01-0%d" % i,
        "coauthors": [],
        "message": "m",
        "author_name": "Ada",
        "subject": "s",
    }
    for i, c in enumerate(["c1", "c2", "c3"], 1)
]


# ------------------------------------------------- layer 2 emits a pointer
def test_an_instance_locates_a_code_block_without_quoting_it():
    assert "matched_code" not in INSTANCE_COLUMNS
    for k in (
        "full_name",
        "commit_sha",
        "file_path",
        "line_start",
        "line_end",
        "col_start",
        "col_end",
    ):
        assert k in INSTANCE_COLUMNS, k


def test_an_instance_does_not_restate_what_layer_1_already_holds():
    # All of these are one join away on (full_name, commit_sha).
    for k in (
        "author_date",
        "author_name",
        "author_timestamp",
        "coauthors",
        "commit_subject",
        "message",
        "sloc",
        "python_floor",
    ):
        assert k not in INSTANCE_COLUMNS, k


# ----------------------------------------- pairing references, not copies
def test_annotation_adds_only_what_cannot_be_joined():
    # cut / pair_source / non_idiomatic are pairing's own findings. Commit
    # facts are not: they belong to repo_commits.jsonl.
    assert set(PAIRING_COLUMNS) == {"cut", "pair_source", "non_idiomatic"}


def test_the_annotated_row_carries_no_commit_columns():
    out = pair([_inst()], COMMITS)[0]
    for k in (
        "author_name",
        "coauthors",
        "commit_subject",
        "authored_at",
        "ai_coauthored",
        "author_date",
    ):
        assert k not in out, k


def test_the_counterpart_is_a_reference_not_a_copy_of_its_source():
    rows = [_inst("c1", "legacy", ls=4), _inst("c2", "modern", ls=9)]
    out = [r for r in pair(rows, COMMITS) if r["side"] == "modern"][0]
    ni = out["non_idiomatic"]
    assert set(ni) == {"commit_sha", "file_path", "line_start", "line_end"}
    assert ni["commit_sha"] == "c1" and ni["line_start"] == 4
    assert "matched_code" not in ni


def test_pairing_still_works_without_any_source_text():
    # The join is on location and ordering. It never needed the text --
    # that was convenience, and it cost 29% of the output.
    rows = [_inst("c1", "legacy"), _inst("c2", "modern")]
    out = [r for r in pair(rows, COMMITS) if r["side"] == "modern"][0]
    assert out["cut"] == "paired" and out["pair_source"] == "migration_commit"


def test_ordering_comes_from_the_commit_table_not_from_the_instance():
    # Instances carry no date, so layer 3 must look the commit up. If it
    # silently fell back to instance order the pairing would be wrong
    # whenever detection emitted rows out of history order.
    rows = [_inst("c3", "modern"), _inst("c1", "legacy")]
    out = [r for r in pair(rows, COMMITS) if r["side"] == "modern"][0]
    assert out["cut"] == "paired"


def test_an_instance_whose_commit_is_unknown_is_not_paired_on_a_guess():
    rows = [_inst("zz", "legacy"), _inst("c2", "modern")]
    out = [r for r in pair(rows, COMMITS) if r["side"] == "modern"][0]
    assert out["cut"] == "unpaired"


# --------------------------------------------------- resolving back to code
def test_a_row_can_be_resolved_back_to_its_source_lines():
    from sim_miner.benchmark.build import slice_lines

    src = "a\nb\nc\nd\ne\n"
    assert slice_lines(src, 2, 4) == "b\nc\nd"


def test_resolving_is_one_indexed_and_inclusive():
    from sim_miner.benchmark.build import slice_lines

    assert slice_lines("x\ny\n", 1, 1) == "x"
    assert slice_lines("x\ny\n", 1, 2) == "x\ny"


def test_resolving_past_the_end_clamps_rather_than_raising():
    from sim_miner.benchmark.build import slice_lines

    assert slice_lines("x\n", 1, 99) == "x"
    assert slice_lines("x\n", 50, 60) == ""


# ------------------------------------- the dataset stops at identification
def test_the_dataset_carries_no_pairing_columns():
    # A pair is a TASK, not a fact. "Here is legacy, produce modern" is an
    # evaluation construct; where an idiom occurs and what floor applied
    # are historical facts. Facts are the dataset, tasks are the eval.
    from sim_miner.benchmark.build import INSTANCE_COLUMNS

    for k in ("cut", "pair_source", "non_idiomatic"):
        assert k not in INSTANCE_COLUMNS, k


def test_side_stays_because_it_is_a_fact_about_the_code():
    # "This is the legacy form of PEP 604" is observable in one file.
    # Pairing two sides TOGETHER is the task that moves to eval.
    from sim_miner.benchmark.build import INSTANCE_COLUMNS

    assert "side" in INSTANCE_COLUMNS
    assert "pep" in INSTANCE_COLUMNS and "idiom_id" in INSTANCE_COLUMNS


# ------------------------------------- the dataset does not depend on an eval
def test_the_dataset_package_never_imports_the_evaluation_package():
    # One direction only. The dataset has to be buildable and checkable
    # with no eval in existence; an eval is free to read the dataset.
    # If this ever reverses, "what is a fact" starts being decided by
    # what a scoring script happens to need.
    import ast

    for mod in (ROOT / "sim_miner" / "benchmark").glob("*.py"):
        tree = ast.parse(mod.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                name = ("." * node.level) + (node.module or "")
                assert "evaluation" not in name, "%s imports %s" % (mod.name, name)
            elif isinstance(node, ast.Import):
                for a in node.names:
                    assert "evaluation" not in a.name, mod.name


def test_building_the_dataset_does_not_call_pairing():
    import inspect
    from sim_miner.benchmark import build

    src = inspect.getsource(build)
    for name in ("pair(", "annotate(", "PAIRING_COLUMNS"):
        assert name not in src, name
