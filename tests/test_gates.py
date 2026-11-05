"""Stage 2 of the criterion: twelve pass/fail checks, no scoring.

A gate must say WHY it rejected, because standing rule 5 is a funnel report and
the funnel is just these counts.
"""

import sys, pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from sim_miner.corpus.gates import Candidate, apply_gates, gate_config
from sim_miner.runconfig import DEFAULTS as _RUN

DEFAULTS = gate_config(_RUN)


def _cand(**kw):
    base = dict(
        full_name="owner/repo",
        stars=1200,
        is_fork=False,
        is_archived=False,
        is_mirror=False,
        is_template=False,
        py_files=180,
        committers=12,
        license_spdx="MIT",
        has_packaging_manifest=True,
        notebook_share=0.0,
    )
    base.update(kw)
    return Candidate(**base)


def test_a_normal_library_passes():
    assert apply_gates(_cand(), DEFAULTS).passed


def test_awesome_python_is_rejected_despite_323501_stars():
    # Measured 2026-09-27: 323,501 stars, GitHub reports Python as the primary
    # language, and the repo holds 9 .py files (all building its own website)
    # against 88 markdown files. On stars alone it would rank first in the corpus.
    v = apply_gates(
        _cand(
            full_name="vinta/awesome-python",
            stars=323501,
            py_files=9,
            has_packaging_manifest=False,
        ),
        DEFAULTS,
    )
    assert not v.passed
    # The file minimum is off by default (4 November 2026); the missing
    # packaging manifest still keeps it out.
    assert v.failed_gate == "require_packaging_manifest"


def test_the_file_minimum_is_off_by_default_so_a_small_package_passes():
    # Optional since 4 November 2026: null turns it off, a number turns it on.
    assert DEFAULTS["min_py_files"] is None
    assert apply_gates(_cand(py_files=3), DEFAULTS).passed


def test_the_file_minimum_still_applies_when_a_run_sets_one():
    on = dict(DEFAULTS, min_py_files=30)
    v = apply_gates(_cand(full_name="vinta/awesome-python", py_files=9), on)
    assert v.failed_gate == "min_py_files"


def test_a_rejection_says_which_gate_and_why():
    v = apply_gates(_cand(committers=1), DEFAULTS)
    assert not v.passed
    assert v.failed_gate == "min_committers"
    assert "1" in v.reason and "2" in v.reason


# ---------------------------------------------------- driven by config.yaml
RUN_DEFAULTS = _RUN


def _cand(**kw):
    base = dict(
        full_name="o/r",
        stars=1000,
        is_fork=False,
        is_mirror=False,
        is_template=False,
        is_archived=False,
        committers=5,
        py_files=100,
        license_spdx="MIT",
        has_packaging_manifest=True,
        notebook_share=0.0,
    )
    base.update(kw)
    return Candidate(**base)


def test_the_gates_read_the_run_config_not_their_own_constants():
    # Editing config.yaml must change a run. A second defaults dict inside
    # gates.py meant the file was decoration.
    import inspect
    from sim_miner.corpus import gates

    assert "DEFAULTS = {" not in inspect.getsource(gates)


def test_config_names_map_onto_the_gate_checks():
    cfg = gate_config(RUN_DEFAULTS)
    for k in (
        "min_committers",
        "min_py_files",
        "exclude_archived",
        "require_license",
        "max_notebook_share",
    ):
        assert k in cfg, k


def test_tuning_a_threshold_in_the_config_changes_the_verdict():
    tight = gate_config({"gates": dict(RUN_DEFAULTS["gates"], min_py_files=500)})
    assert apply_gates(_cand(py_files=100), tight).failed_gate == "min_py_files"
    loose = gate_config({"gates": dict(RUN_DEFAULTS["gates"], min_py_files=10)})
    assert apply_gates(_cand(py_files=100), loose).passed


def test_archived_repositories_pass_by_default():
    # exclude_archived: false. An archived project still contains code that
    # was written; dropping it biases toward currently-active projects.
    assert apply_gates(_cand(is_archived=True), gate_config(RUN_DEFAULTS)).passed


def test_archived_can_be_excluded_when_asked():
    cfg = gate_config({"gates": dict(RUN_DEFAULTS["gates"], exclude_archived=True)})
    assert apply_gates(_cand(is_archived=True), cfg).failed_gate == "exclude_archived"


def test_an_unlicensed_repo_passes_by_default():
    # require_license: false. The reference design means no mined licence
    # propagates, so the redistribution argument is gone. It was removing
    # 61 of 440 repositories.
    assert apply_gates(_cand(license_spdx=None), gate_config(RUN_DEFAULTS)).passed


def test_a_licence_outside_the_allowlist_passes_when_licences_are_not_required():
    # The allowlist used to reject independently of require_license, which
    # removed a further 45. It is one decision, not two.
    assert apply_gates(_cand(license_spdx="GPL-3.0"), gate_config(RUN_DEFAULTS)).passed


def test_the_allowlist_applies_once_licences_are_required():
    cfg = gate_config({"gates": dict(RUN_DEFAULTS["gates"], require_license=True)})
    assert (
        apply_gates(_cand(license_spdx="GPL-3.0"), cfg).failed_gate
        == "license_allowlist"
    )
    assert apply_gates(_cand(license_spdx=None), cfg).failed_gate == "require_license"
    assert apply_gates(_cand(license_spdx="MIT"), cfg).passed


def test_a_null_notebook_share_disables_that_gate():
    assert apply_gates(_cand(notebook_share=0.99), gate_config(RUN_DEFAULTS)).passed


def test_a_notebook_share_can_be_enforced_when_set():
    cfg = gate_config({"gates": dict(RUN_DEFAULTS["gates"], max_notebook_share=0.5)})
    assert (
        apply_gates(_cand(notebook_share=0.9), cfg).failed_gate == "max_notebook_share"
    )


def test_stars_are_not_re_checked_here():
    # The frame query already filters on stars per band
    # (stars:500..999 and so on), so a second check in the gates was
    # redundant. A repo only reaches this stage by passing the frame.
    import inspect
    from sim_miner.corpus import gates

    assert "min_stars" not in inspect.getsource(gates)
    assert "min_stars" not in RUN_DEFAULTS["gates"]
    assert apply_gates(_cand(stars=1), gate_config(RUN_DEFAULTS)).passed
