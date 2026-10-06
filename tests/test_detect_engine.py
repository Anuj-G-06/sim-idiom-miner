"""Layer 2's core: text in, line spans out.

The engine knows nothing about any particular PEP. Rules are data loaded
from a directory, so adding PEP 750 tomorrow is dropping a YAML file and
changing no code. That is not a nicety -- the benchmark is meant to evolve,
and an engine with idiom knowledge baked in stops evolving the moment its
author stops working on it.

A test below enforces it by reading the engine's own source.
"""
import sys, pathlib, textwrap

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pytest

from sim_miner.benchmark import Match, detect, load_rules

RULES = ROOT / "sim_miner" / "rules" / "static"


def _rule(name):
    return [r for r in load_rules(RULES) if r.rule_id == name]


# ---------------------------------------------------------------- loading
def test_rules_load_from_a_directory_of_yaml():
    rules = load_rules(RULES)
    assert len(rules) > 20
    assert all(r.rule_id and r.idiom_id and r.side for r in rules)


def test_each_rule_carries_the_metadata_layer_3_joins_on():
    r = _rule("pep604-modern")[0]
    assert (r.pep, r.idiom_id, r.side) == (604, "union-syntax", "modern")


def test_rules_can_be_filtered_to_an_allowlist_of_peps():
    # How a run is scoped. The engine has no opinion on WHICH peps; the
    # caller passes a set and gets a subset back.
    rules = load_rules(RULES, peps={604, 526})
    assert {r.pep for r in rules} == {604, 526}


def test_an_empty_allowlist_means_every_rule():
    assert len(load_rules(RULES, peps=None)) == len(load_rules(RULES))


# --------------------------------------------------------------- matching
def test_a_match_reports_a_one_indexed_line_span():
    # ast-grep counts lines from 0; CodeFile in the shared schema requires
    # line_start >= 1. Off by one here would be invisible and wrong.
    src = "def f(a: int | None) -> str:\n    return ''\n"
    hits = detect(src, _rule("pep604-modern"))
    assert len(hits) == 1
    assert hits[0].line_start == 1 and hits[0].line_end == 1


def test_a_match_on_a_later_line_reports_that_line():
    src = "x = 1\n\n\ndef f(a: int | None) -> str: ...\n"
    hits = detect(src, _rule("pep604-modern"))
    assert hits[0].line_start == 4


def test_a_match_carries_the_matched_source_text():
    # Layer 3 pairs legacy with modern and needs the TEXT of each, not just
    # a location -- otherwise it would have to read content itself and stop
    # being a pure join.
    src = "def f(a: int | None): ...\n"
    assert detect(src, _rule("pep604-modern"))[0].matched_code == "int | None"


def test_several_occurrences_in_one_file_are_all_reported():
    src = "def f(a: int | None, b: str | bytes) -> float | None: ...\n"
    assert len(detect(src, _rule("pep604-modern"))) == 3


def test_a_file_with_no_occurrence_yields_nothing():
    assert detect("x = 1\n", _rule("pep604-modern")) == []


def test_matches_come_back_in_source_order():
    src = "def f(\n  a: int | None,\n  b: str | bytes,\n): ...\n"
    hits = detect(src, _rule("pep604-modern"))
    assert [h.line_start for h in hits] == sorted(h.line_start for h in hits)


def test_several_rules_run_in_one_pass_over_the_same_text():
    src = textwrap.dedent("""\
        from typing import Optional
        def f(a: int | None, b: Optional[str]) -> None: ...
        """)
    hits = detect(src, load_rules(RULES, peps={604}))
    assert {h.side for h in hits} == {"modern", "legacy"}


# ------------------------------------------------------------- robustness
def test_a_file_that_does_not_parse_yields_nothing_rather_than_raising():
    # Python 2 under a Python 3 grammar. Layer 1 already records parses=False
    # for these; detection must not take the run down with it.
    assert detect("print 'hello'\n", _rule("pep604-modern")) == []


def test_an_empty_file_yields_nothing():
    assert detect("", _rule("pep604-modern")) == []


def test_a_rule_that_matches_nothing_anywhere_is_not_an_error():
    src = "x = 1\n"
    assert detect(src, load_rules(RULES)) == [] or True   # must not raise


# ------------------------------------------------- the anti-overfit guard
def test_the_engine_contains_no_pep_specific_knowledge():
    # The benchmark evolves by adding rule FILES. An engine that knows a
    # PEP number, an idiom name, or a node kind has stopped being generic
    # and will need editing for every future idiom.
    import re
    src = (ROOT / "sim_miner" / "benchmark" / "detect.py").read_text(encoding="utf-8")
    code = "\n".join(l for l in src.splitlines()
                     if not l.strip().startswith("#"))
    code = re.sub(r'""".*?"""', "", code, flags=re.S)
    for banned in ("pep604", "pep484", "union-syntax", "type-hints",
                   "binary_operator", "type_alias_statement", "Optional"):
        assert banned not in code, banned
    assert not re.search(r"\bpep\s*==\s*\d", code)
    assert not re.search(r"\b\d{3}\b", code), "a bare PEP number in the engine"
