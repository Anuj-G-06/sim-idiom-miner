"""Pairing a modern block with the legacy one it replaced. EVALUATION-SIDE.

It does NOT re-grain: one instance in, one instance out. It adds what is
true ABOUT an occurrence beyond where it is:

    non_idiomatic + pair_source   the counterpart this replaced
    cut                           paired | unpaired

These are tasks, not facts, which is why they are not on the dataset. The
heuristic here is measured 86.8% wrong (issue #5) and these tests pin its
behaviour so a replacement can be compared against it, not bless it.
"""

import sys, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sim_miner.evaluation import pair


def _inst(commit, side, path="a.py", idiom="union-syntax", ls=10):
    # A reference, not a quotation. The source lives in the clone.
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
    }


def _commit(sha, ts, coauthors=(), message="work", name="Ada"):
    return {
        "full_name": "o/r",
        "commit_sha": sha,
        "author_timestamp": ts,
        "author_date": "2024-01-01",
        "coauthors": list(coauthors),
        "message": message,
        "author_name": name,
        "commit_order": ts,
    }


COMMITS = [_commit("c1", 1), _commit("c2", 2), _commit("c3", 3)]


def test_every_instance_survives_annotation():
    # Layer 3 annotates; it must not drop or merge rows.
    rows = [_inst("c1", "legacy"), _inst("c2", "modern"), _inst("c3", "modern")]
    assert len(pair(rows, COMMITS)) == 3


def test_a_legacy_block_replaced_by_a_modern_one_is_paired():
    rows = [_inst("c1", "legacy", ls=4), _inst("c2", "modern", ls=9)]
    out = {r["commit_sha"]: r for r in pair(rows, COMMITS)}
    m = out["c2"]
    assert m["cut"] == "paired"
    assert m["pair_source"] == "migration_commit"
    assert m["non_idiomatic"]["commit_sha"] == "c1"
    assert m["non_idiomatic"]["line_start"] == 4


def test_a_modern_block_with_no_prior_legacy_is_unpaired():
    out = pair([_inst("c2", "modern")], COMMITS)[0]
    assert out["cut"] == "unpaired"
    assert out["pair_source"] is None and out["non_idiomatic"] is None


def test_pairing_is_per_file_and_per_idiom():
    # A legacy block in another file, or of another idiom, is not the
    # counterpart of this one.
    rows = [
        _inst("c1", "legacy", path="other.py"),
        _inst("c1", "legacy", idiom="type-hints"),
        _inst("c2", "modern"),
    ]
    out = [r for r in pair(rows, COMMITS) if r["side"] == "modern"][0]
    assert out["cut"] == "unpaired"


def test_the_counterpart_must_come_BEFORE_the_modern_block():
    # A legacy form appearing later is not something the modern one
    # replaced; it is a regression, or two styles coexisting.
    rows = [_inst("c3", "legacy"), _inst("c2", "modern")]
    out = [r for r in pair(rows, COMMITS) if r["side"] == "modern"][0]
    assert out["cut"] == "unpaired"


def test_the_nearest_earlier_legacy_is_chosen():
    rows = [
        _inst("c1", "legacy", ls=1),
        _inst("c2", "legacy", ls=2),
        _inst("c3", "modern"),
    ]
    out = [r for r in pair(rows, COMMITS) if r["side"] == "modern"][0]
    assert out["non_idiomatic"]["commit_sha"] == "c2"


def test_a_legacy_block_is_annotated_too_but_never_paired():
    out = pair([_inst("c1", "legacy")], COMMITS)[0]
    assert out["side"] == "legacy" and out["cut"] == "unpaired"


# ------------------------------------------- what layer 3 does NOT add
def test_commit_facts_are_joined_not_copied():
    # author, date, coauthors and subject all live in repo_commits.jsonl,
    # one join away on commit_sha. Copying them onto 1.46M rows cost most
    # of a gigabyte and let the copies drift from their source.
    out = pair([_inst("c2", "modern")], COMMITS)[0]
    for k in (
        "authored_at",
        "author_name",
        "coauthors",
        "commit_subject",
        "ai_coauthored",
        "author_date",
    ):
        assert k not in out, k


def test_mining_still_publishes_no_verdict_on_authorship():
    # The human/AI question is answered downstream from the commit row.
    # Layer 3 emits no field for it at all, which is a stronger statement
    # than emitting one set to None.
    out = pair([_inst("c2", "modern")], COMMITS)[0]
    assert "ai_coauthored" not in out


def test_an_instance_whose_commit_is_missing_is_left_unpaired():
    out = pair([_inst("zz", "modern")], COMMITS)[0]
    assert out["cut"] == "unpaired"


def test_no_pep_specific_logic_in_the_matcher():
    import re

    src = (ROOT / "sim_miner" / "evaluation" / "pairing.py").read_text(encoding="utf-8")
    code = re.sub(r'""".*?"""', "", src, flags=re.S)
    code = "\n".join(l for l in code.splitlines() if not l.strip().startswith("#"))
    assert not re.search(r"\b\d{3}\b", code), "a bare PEP number in the matcher"
    for banned in ("union-syntax", "type-hints", "Optional"):
        assert banned not in code, banned
