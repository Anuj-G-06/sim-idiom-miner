"""The agent's file_read, python_tool and ast_grep, run on the host with a stand-in /pydocs."""

import json

import pytest

from sim_miner.agent.tools import ast_grep, file_read, python_tool
from sim_miner.mining.doc_miner import interpreter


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


# ---------------------------------------------------------------- file_read
def test_reads_a_file_and_lists_a_directory():
    assert file_read("walrus/example_02.py") == "n = len(a)\n"
    assert file_read("/pydocs/walrus") == "example_01.py\nexample_02.py"


def test_cannot_read_outside_pydocs():
    assert file_read("../secret.py") == "error: ../secret.py is outside /pydocs"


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
    monkeypatch.setattr("sim_miner.agent.tools.TIMEOUT", 1)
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
