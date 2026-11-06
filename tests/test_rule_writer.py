"""The rule-writing agent's task message and tool-call log, without calling Bedrock."""

import json
from types import SimpleNamespace

import pytest

# Same guard as test_agent_tools.py: `strands` is the optional `agent` extra,
# and an ImportError here would abort collection for the whole suite.
pytest.importorskip("strands", reason="install the 'agent' extra to run these")

from sim_miner.agent.rule_writer import TOOLS, ToolCallLog, task


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    pydocs = tmp_path / "pydocs"
    pydocs.mkdir()
    manifest = {"idioms": {"walrus": {"pep": 572}, "union-syntax": {"pep": 604}}}
    (pydocs / "manifest.json").write_text(json.dumps(manifest))
    monkeypatch.setenv("PYTHON_VERSION", "3.10")
    monkeypatch.setenv("PYDOCS_DIR", str(pydocs))
    monkeypatch.setenv("RULES_DIR", str(tmp_path / "rules"))
    return tmp_path


def test_the_task_names_the_release_and_its_idioms():
    text = task("3.10")
    assert text.startswith("Python 3.10 has just been released.")
    assert "- walrus (PEP 572)" in text and "- union-syntax (PEP 604)" in text
    assert "There are no rules yet" in text
    assert "documentation for this release, including What's New, is in /pydocs/docs" in text
    assert "an idiom whose PEP replaces no older form gets no legacy rule" in text


def test_the_task_counts_the_rules_carried_over(env):
    (env / "rules").mkdir()
    (env / "rules" / "walrus.yml").write_text("id: walrus\n")
    assert "/rules holds 1 rules from earlier releases." in task("3.10")


def test_every_tool_call_is_logged(env):
    log = env / "logs" / "tool_calls.jsonl"
    event = SimpleNamespace(
        tool_use={"name": "add_rule", "input": {"rule_yaml": "id: walrus"}},
        result={"status": "success", "content": [{"text": "add: walrus"}]},
        agent=SimpleNamespace(
            event_loop_metrics=SimpleNamespace(
                accumulated_usage={"inputTokens": 120, "outputTokens": 30, "totalTokens": 150}
            )
        ),
    )
    ToolCallLog(log).log(event)
    entry = json.loads(log.read_text())
    assert (entry["python"], entry["tool"], entry["status"], entry["result"], entry["usage"]) == (
        "3.10",
        "add_rule",
        "success",
        "add: walrus",
        {"inputTokens": 120, "outputTokens": 30, "totalTokens": 150},
    )


def test_the_agent_has_its_ten_tools():
    assert [t.tool_name for t in TOOLS] == [
        "file_read",
        "python_tool",
        "ast_grep",
        "notebook",
        "add_rule",
        "modify_rule",
        "delete_rule",
        "compile_rules",
        "run_rules",
        "evaluate_rules",
    ]
