"""The rule the agent outputs: plain data with a version-dependent verdict."""

from sim_miner.agent import Rule
from sim_miner.benchmark import detect, load_rules


def make(**over):
    base = dict(
        rule_id="optional-subscript",
        idiom_id="union-syntax",
        pep=484,
        description="Optional[X] or Union[...] in an annotation",
        modern_from="3.5",
        derived_from=["typing.rst: Optional, Union"],
        body={"rule": {"kind": "generic_type", "regex": "^(Optional|Union)"}},
    )
    base.update(over)
    return Rule(**base)


def test_a_form_before_it_exists_has_no_verdict():
    assert make().verdict_at("3.4") is None


def test_a_current_form_is_modern():
    assert make().verdict_at("3.14") == "modern"


def test_a_superseded_form_flips_to_legacy_at_legacy_from():
    r = make(legacy_from="3.10")
    assert (r.verdict_at("3.9"), r.verdict_at("3.10")) == ("modern", "legacy")


def test_yaml_round_trips():
    r = make(
        legacy_from="3.10",
        history=[{"action": "supersede", "at_python": "3.10", "reason": "PEP 604"}],
    )
    assert Rule.from_yaml(r.to_yaml()) == r


def test_the_detection_engine_loads_the_yaml_it_writes(tmp_path):
    (tmp_path / "r.yml").write_text(make().to_yaml(), encoding="utf-8")
    hits = detect(
        "from typing import Optional\ndef f(a: Optional[int]): ...\n",
        load_rules(tmp_path),
    )
    assert [h.matched_code for h in hits] == ["Optional[int]"]
