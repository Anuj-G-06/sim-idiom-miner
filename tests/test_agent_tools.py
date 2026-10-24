"""The agent's tools, run on the host with a stand-in /pydocs and /rules."""

import json

import pytest

from sim_miner.agent.rule_tools import (
    add_rule,
    compile_rules,
    delete_rule,
    evaluate_rules,
    modify_rule,
    run_rules,
)
from sim_miner.agent.run_tools import ast_grep, file_read, python_tool
from sim_miner.mining.doc_miner import interpreter
from sim_miner.schemas.rule import Action


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    pydocs = tmp_path / "pydocs"
    (pydocs / "walrus").mkdir(parents=True)
    (pydocs / "walrus" / "example_01.py").write_text("if (n := len(a)) > 10:\n    pass\n")
    (pydocs / "walrus" / "example_02.py").write_text("n = len(a)\n")
    (tmp_path / "secret.py").write_text("x = 1\n")
    interpreters = tmp_path / "interpreters.json"
    interpreters.write_text(json.dumps({v: interpreter(v) for v in ("3.9", "3.10")}))
    monkeypatch.setenv("PYTHON_VERSION", "3.10")
    monkeypatch.setenv("PYDOCS_DIR", str(pydocs))
    monkeypatch.setenv("INTERPRETERS", str(interpreters))
    monkeypatch.setenv("RULES_DIR", str(tmp_path / "rules"))
    return tmp_path


# ---------------------------------------------------------------- file_read
def test_reads_a_file_and_lists_a_directory():
    assert file_read("walrus/example_02.py") == "n = len(a)\n"
    assert file_read("/pydocs/walrus") == "example_01.py\nexample_02.py"


def test_reads_the_saved_rules():
    add_rule(WALRUS)
    assert file_read("/rules") == "walrus.yml"
    assert file_read("/rules/walrus.yml") == WALRUS


def test_cannot_read_outside_pydocs_and_rules():
    assert file_read("../secret.py") == "error: ../secret.py is outside /pydocs and /rules"
    assert file_read("/rules/../secret.py").endswith("is outside /pydocs and /rules")


# ---------------------------------------------------------------- python_tool
def test_runs_code_with_the_current_version_by_default():
    out = python_tool("import sys; print(sys.version_info[:2])")
    assert "exit code 0" in out and "(3, 10)" in out


def test_an_earlier_version_shows_where_syntax_stops_being_valid():
    match = "match 1:\n    case 1: pass\n"
    assert "exit code 0" in python_tool(match, version="3.10")
    assert "SyntaxError" in python_tool(match, version="3.9")


def test_a_version_without_an_interpreter_is_refused():
    out = python_tool("print(1)", version="3.11")
    assert out.startswith("error: no interpreter for Python 3.11") and "3.9, 3.10" in out


def test_a_run_that_does_not_finish_is_stopped(monkeypatch):
    monkeypatch.setattr("sim_miner.agent.run_tools.TIMEOUT", 1)
    assert python_tool("while True: pass") == "error: timed out after 1s"


# ---------------------------------------------------------------- ast_grep
def test_runs_a_pattern_over_the_examples():
    out = ast_grep(["run", "--lang", "python", "--pattern", "$N := $V", "walrus/"])
    assert out.startswith("exit code 0") and "example_01.py" in out and "example_02.py" not in out


def test_scans_with_an_inline_rule():
    rule = "id: walrus\nlanguage: python\nrule: {kind: named_expression}\n"
    out = ast_grep(["scan", "--inline-rules", rule, "--json=compact", "walrus/"])
    assert json.loads(out.split("--- stdout\n")[1].split("--- stderr")[0])[0]["text"] == "n := len(a)"


def test_shows_how_tree_sitter_parses_a_pattern():
    out = ast_grep(["run", "--lang", "python", "--pattern", "x: Optional[int]", "--debug-query=cst"])
    assert "generic_type" in out


def test_reports_ast_grep_errors():
    out = ast_grep(["scan", "--inline-rules", "rule: {kind: no_such_kind}", "walrus/"])
    assert not out.startswith("exit code 0")


# ---------------------------------------------------------------- rules
WALRUS = """\
id: walrus
language: python
metadata:
  idiom_id: walrus
  pep: "572"
  description: an assignment expression
  modern_from: "3.8"
  derived_from: [walrus/pep-0572.rst]
rule: {kind: named_expression}
"""


def test_the_actions_are_add_delete_extend_repair_supersede():
    assert [a.value for a in Action] == ["add", "delete", "extend", "repair", "supersede"]


def test_adding_a_rule_saves_it_as_written(env):
    assert add_rule(WALRUS) == "add: walrus"
    assert (env / "rules" / "walrus.yml").read_text() == WALRUS


def test_a_rule_is_added_once():
    add_rule(WALRUS)
    assert add_rule(WALRUS).startswith("error: a rule walrus already exists")


def test_a_rule_without_its_metadata_is_refused():
    assert add_rule("id: x\nrule: {kind: named_expression}\n").startswith("error: a rule needs")
    no_pep = WALRUS.replace('  pep: "572"\n', '')
    assert add_rule(no_pep).startswith("error: the metadata is not valid")


def test_a_rule_ast_grep_rejects_is_refused(env):
    bad = WALRUS.replace("kind: named_expression", "kind: no_such_kind")
    assert add_rule(bad).startswith("error: ast-grep rejected the rule")
    assert not (env / "rules" / "walrus.yml").exists()


def test_modifying_a_rule_replaces_it(env):
    add_rule(WALRUS)
    superseded = WALRUS.replace('modern_from: "3.8"', 'modern_from: "3.8"\n  legacy_from: "3.10"')
    assert modify_rule("walrus", superseded, Action.SUPERSEDE) == "supersede: walrus"
    assert (env / "rules" / "walrus.yml").read_text() == superseded


def test_modify_takes_extend_repair_or_supersede_and_keeps_the_id():
    add_rule(WALRUS)
    assert modify_rule("walrus", WALRUS, Action.ADD).startswith("error: use add_rule for add")
    assert modify_rule("walrus", WALRUS, Action.DELETE).startswith("error: use delete_rule")
    other = WALRUS.replace("id: walrus", "id: other")
    assert modify_rule("walrus", other, Action.EXTEND).startswith("error: the new rule's id is other")
    assert modify_rule("missing", WALRUS, Action.REPAIR).startswith("error: there is no rule missing")


def test_deleting_a_rule_removes_it(env):
    add_rule(WALRUS)
    assert delete_rule("walrus") == "delete: walrus"
    assert not (env / "rules" / "walrus.yml").exists()


def test_compile_rules_checks_every_saved_rule():
    assert compile_rules() == "no rules yet"
    add_rule(WALRUS)
    assert compile_rules() == "walrus: ok"


def test_run_rules_reports_what_the_saved_rules_match():
    add_rule(WALRUS)
    out = run_rules("walrus")
    assert out.startswith("exit code 0") and "[walrus]" in out and "example_01.py" in out
    assert "example_02.py" not in out


def test_code_cannot_see_the_agents_environment(monkeypatch):
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "do-not-leak")
    out = python_tool("import os; print(sorted(os.environ))")
    assert "exit code 0" in out and "AWS_SECRET_ACCESS_KEY" not in out


def test_evaluate_rules_reports_coverage_per_idiom(env):
    (env / "pydocs" / "manifest.json").write_text('{"idioms": {"walrus": {"pep": 572}}}')
    assert evaluate_rules("walrus") == (
        "walrus: 0 of 2 examples matched by its 0 rules\n"
        "  no rule matches walrus/example_01.py: if (n := len(a)) > 10:\n"
        "  no rule matches walrus/example_02.py: n = len(a)"
    )
    add_rule(WALRUS)
    assert evaluate_rules() == (
        "walrus: 1 of 2 examples matched by its 1 rules\n"
        "  walrus matches 1\n"
        "  no rule matches walrus/example_02.py: n = len(a)"
    )
