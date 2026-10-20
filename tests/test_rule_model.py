"""The rule the agent outputs: plain data with a version-dependent verdict."""

from sim_miner.agent import Rule
from sim_miner.benchmark import detect, load_rules


def make(**over):
    base = dict(
        rule_id="optional-subscript",
        idiom_id="union-syntax",
        pep="484",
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


def test_the_pep_enum_is_the_taxonomys_peps():
    from sim_miner.schemas.rule import Pep
    from sim_miner.schemas.taxonomy import ALL_IDIOMS

    assert {int(p.value) for p in Pep} == {
        n for s in ALL_IDIOMS for n in (s.pep, *s.extra_peps)
    }


def test_versions_are_python_3_0_to_3_15():
    from sim_miner.schemas.rule import PythonVersion

    assert [v.value for v in PythonVersion][:2] == ["3.0", "3.1"]
    assert PythonVersion("3.15") is PythonVersion.PY3_15
    assert len(PythonVersion) == 16


def test_a_rule_names_a_real_version_and_a_taxonomy_pep():
    import pydantic
    import pytest

    for bad in (dict(pep="9999"), dict(modern_from="3.99"), dict(legacy_from="4.0")):
        with pytest.raises(pydantic.ValidationError):
            make(**bad)


def test_an_unquoted_version_in_yaml_is_rejected():
    # YAML reads 3.10 as the number 3.1, so versions must be quoted
    import pydantic
    import pytest

    text = make().to_yaml().replace("modern_from: '3.5'", "modern_from: 3.10")
    with pytest.raises(pydantic.ValidationError):
        Rule.from_yaml(text)
