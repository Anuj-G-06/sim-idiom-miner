"""The wild miner: one scan per file, recording imports, alias uses and idiom matches as facts."""

import pytest

from sim_miner.mining.wild_miner import load_rules, mine

RULES = {
    "override-decorator": """\
id: override-decorator
metadata: {idiom_id: override-decorator, modern_from: '3.12'}
rule: {kind: decorator, has: {kind: identifier, regex: '^override$'}}
""",
    "optional": """\
id: optional
metadata: {idiom_id: union-syntax, modern_from: '3.5', legacy_from: '3.10'}
rule: {kind: generic_type, has: {kind: identifier, regex: '^(Optional|Union)$'}}
""",
    "walrus": """\
id: walrus
metadata: {idiom_id: walrus, modern_from: '3.8'}
rule: {kind: named_expression}
""",
}


@pytest.fixture
def rules(tmp_path):
    for name, text in RULES.items():
        (tmp_path / f"{name}.yml").write_text(text)
    return load_rules(tmp_path)


def test_a_rule_with_legacy_from_is_legacy(rules):
    assert {r["rule_id"]: r["form"] for r in rules} == {"optional": "legacy", "override-decorator": "modern",
                                                        "walrus": "modern"}


def test_every_name_an_import_binds_is_recorded(rules):
    code = ("from __future__ import annotations\n"
            "from typing import (\n    Self,\n    override as ov,\n)\n"
            "from typing_extensions import TypeIs\n"
            "import typing as t\nimport os, sys\n")
    assert [(f["module"], f["name"], f["alias"], f["line"]) for f in mine(code, rules)["imports"]] == [
        ("__future__", "annotations", None, 1), ("typing", "Self", None, 3), ("typing", "override", "ov", 4),
        ("typing_extensions", "TypeIs", None, 6), (None, "typing", "t", 7), (None, "os", None, 8),
        (None, "sys", None, 8)]


def test_every_use_of_an_alias_is_recorded_but_not_the_alias_in_its_import(rules):
    code = "from typing import Self as S, override as ov\nclass C:\n    @ov\n    def m(self) -> S: ...\n"
    assert [(a["alias"], a["name"], a["module"], a["line"]) for a in mine(code, rules)["aliases"]] == [
        ("ov", "override", "typing", 3), ("S", "Self", "typing", 4)]


def test_an_attribute_with_an_alias_name_is_not_an_alias_use(rules):
    assert mine("from typing import Self as S\nx = obj.S\n", rules)["aliases"] == []


def test_idiom_matches_are_recorded_as_found_without_any_linking(rules):
    code = ("from typing import Optional\ndef f(x: Optional[int]): ...\n"
            "def override(g):\n    return g\nclass C:\n    @override\n    def m(self): ...\n"
            "if (n := len(a)) > 1:\n    pass\n")
    ms = mine(code, rules)["matches"]
    assert [(m["rule_id"], m["form"], m["line_start"]) for m in ms] == [
        ("optional", "legacy", 2), ("override-decorator", "modern", 6), ("walrus", "modern", 8)]
    assert ms[0]["code"] == "Optional[int]"
    assert ms[2]["code"] == "n := len(a)"


def test_broken_code_does_not_stop_the_miner(rules):
    assert set(mine("def (:\n    from typing import\n", rules)) == {"imports", "aliases", "matches"}
