"""Standing rule 5: report what the filters throw away, with counts."""

import sys, pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from sim_miner.corpus.funnel import Funnel


def test_counts_what_each_gate_removed():
    f = Funnel(framed=100)
    f.rejected("py_files_min", "a/one")
    f.rejected("py_files_min", "a/two")
    f.rejected("committers_min", "a/three")
    f.survived(97)
    assert f.removed_by == {"py_files_min": 2, "committers_min": 1}
    assert f.report()["framed"] == 100
    assert f.report()["survived"] == 97


def test_names_the_repos_it_dropped_so_a_decision_is_auditable():
    f = Funnel(framed=2)
    f.rejected("require_license", "owner/unlicensed")
    assert "owner/unlicensed" in f.examples["require_license"]
