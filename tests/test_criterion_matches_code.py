"""criterion-v1.yaml is the pre-registered spec. These tests make it executable.

A spec that drifts from the code is worse than no spec: it is a claim about
what was done that is no longer true, and nothing catches it. This file is the
thing that catches it.
"""

import sys, pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import yaml

from sim_miner.corpus.rank import FINAL_TERMS

ROOT = pathlib.Path(__file__).resolve().parent.parent
SPEC = yaml.safe_load((ROOT / "criterion-v1.yaml").read_text(encoding="utf-8"))


def test_the_ranking_terms_in_the_spec_are_the_terms_the_code_scores():
    assert tuple(t["id"] for t in SPEC["rank_final"]["terms"]) == FINAL_TERMS


def test_every_ranking_term_states_why_it_is_there():
    for t in SPEC["rank_final"]["terms"]:
        assert t["why"].strip(), t["id"]


def test_no_ranking_term_can_see_whether_an_idiom_is_present():
    # Standing rule 3, enforced on the SPEC as well as on the code. A term that
    # could see the numerator would guarantee our own result.
    forbidden = {
        "idiom",
        "adoption",
        "modern",
        "legacy",
        "coverage",
        "typed",
        "annotated",
        "pep",
    }
    for t in SPEC["rank_final"]["terms"]:
        blob = (t["id"] + " " + str(t["measure"])).lower()
        assert not any(f in blob for f in forbidden), t["id"]


def test_a_stage_the_code_does_not_run_is_marked_not_performed():
    # Both of these were really removed. The spec records them as retired
    # rather than deleting them, so the pre-registered history stays readable
    # -- but it must not claim they still run.
    for key in ("dedup", "rank_prefilter"):
        assert SPEC[key]["performed_here"] is False, key
        assert SPEC[key]["rationale"].strip(), key


def test_mining_declares_no_duplicate_verdict():
    # Equivalence is AST-level and belongs to matching. Layer 1 supplies the
    # evidence; a `duplicate` reason here would be a judgement it never made.
    reasons = SPEC["eligibility"].get("reasons") or []
    assert "duplicate" not in reasons, reasons
