"""Stage 2 of the criterion: twelve pass/fail checks, no scoring.

A gate must say WHY it rejected, because standing rule 5 is a funnel report and
the funnel is just these counts.
"""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from sim_miner.corpus.gates import Candidate, DEFAULTS, apply_gates


def _cand(**kw):
    base = dict(full_name="owner/repo", stars=1200, is_fork=False, is_archived=False,
                is_mirror=False, is_template=False, py_files=180, committers=12,
                license_spdx="MIT", has_packaging_manifest=True, notebook_share=0.0)
    base.update(kw)
    return Candidate(**base)


def test_a_normal_library_passes():
    assert apply_gates(_cand(), DEFAULTS).passed


def test_awesome_python_is_rejected_despite_323501_stars():
    # Measured 2026-09-27: 323,501 stars, GitHub reports Python as the primary
    # language, and the repo holds 9 .py files (all building its own website)
    # against 88 markdown files. On stars alone it would rank first in the corpus.
    v = apply_gates(_cand(full_name="vinta/awesome-python", stars=323501,
                          py_files=9, has_packaging_manifest=False), DEFAULTS)
    assert not v.passed
    assert v.failed_gate == "py_files_min"


def test_a_rejection_says_which_gate_and_why():
    v = apply_gates(_cand(committers=1), DEFAULTS)
    assert not v.passed
    assert v.failed_gate == "committers_min"
    assert "1" in v.reason and "2" in v.reason
