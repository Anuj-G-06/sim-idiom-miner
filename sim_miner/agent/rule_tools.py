"""The rule-writing agent's tools for changing and running its rules.

Rules live in /rules (RULES_DIR), one <rule_id>.yml each, saved exactly as
the agent wrote them once they are valid: the Rule model accepts the
metadata and ast-grep accepts the rule. Every change is one of the five
`Action`s; what changed when is read from the agent's tool calls, not
recorded here. Reading a rule is file_read's job.
"""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

import yaml
from pydantic import ValidationError
from strands import tool

from sim_miner.agent.run_tools import TIMEOUT, _rules, ast_grep
from sim_miner.schemas.rule import Action, Rule

# the actions modify_rule takes; add and delete have their own tools
CHANGES = (Action.EXTEND, Action.REPAIR, Action.SUPERSEDE)


def _rule_file(rule_id: str) -> Path:
    return _rules() / f"{rule_id}.yml"


def _problem(rule_yaml: str) -> str | None:
    """Why this is not a rule that can be saved, or None if it is one."""
    try:
        doc = yaml.safe_load(rule_yaml)
    except yaml.YAMLError as e:
        return f"not valid YAML: {e}"
    if not isinstance(doc, dict) or not {"id", "metadata", "rule"} <= doc.keys():
        return "a rule needs `id:`, `metadata:` and `rule:`"
    try:
        Rule.from_yaml(rule_yaml)
    except (ValidationError, TypeError) as e:
        return f"the metadata is not valid: {e}"
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "x.py").write_text("pass\n")
        r = subprocess.run(
            ["ast-grep", "scan", "--inline-rules", rule_yaml, "x.py"],
            cwd=tmp,
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
        )
    if r.returncode != 0:
        return "ast-grep rejected the rule:\n" + (r.stderr or r.stdout).strip()
    return None


@tool
def add_rule(rule_yaml: str) -> str:
    """Add a new rule (action: add).

    The rule is YAML in this form:

        id: optional-subscript
        language: python
        metadata:
          idiom_id: union-syntax
          pep: "604"
          description: Optional[X] / Union[X, Y] in an annotation
          modern_from: "3.5"        # first version where this form is idiomatic
          legacy_from: "3.10"       # first version where a newer idiom replaces it (omit if none)
          derived_from: [union-syntax/pep-0604.rst]
        rule:
          kind: generic_type
          regex: ^(Optional|Union)

    `rule:` (and optional `constraints:`, `utils:`) is an ast-grep rule.

    Args:
        rule_yaml: the rule.

    Returns:
        Confirmation, or why the rule was not accepted.
    """
    problem = _problem(rule_yaml)
    if problem:
        return f"error: {problem}"
    rule_id = yaml.safe_load(rule_yaml)["id"]
    if _rule_file(rule_id).exists():
        return f"error: a rule {rule_id} already exists; use modify_rule to change it"
    _rules().mkdir(parents=True, exist_ok=True)
    _rule_file(rule_id).write_text(rule_yaml)
    return f"{Action.ADD.value}: {rule_id}"


@tool
def modify_rule(rule_id: str, rule_yaml: str, action: Action) -> str:
    """Change an existing rule, saying which kind of change it is.

    Args:
        rule_id: the rule to change.
        rule_yaml: the complete new rule (same form as add_rule; same id).
        action: "extend" (the rule should match more spellings or import
            locations), "repair" (the rule broke, e.g. because the grammar
            changed), or "supersede" (a newer idiom now replaces this form: set
            legacy_from). Use add_rule and delete_rule for "add" and "delete".

    Returns:
        Confirmation, or why the change was not accepted.
    """
    action = Action(action)
    if action not in CHANGES:
        return f"error: use {action.value}_rule for {action.value}; modify_rule takes extend, repair or supersede"
    if not _rule_file(rule_id).exists():
        return f"error: there is no rule {rule_id}; use add_rule"
    problem = _problem(rule_yaml)
    if problem:
        return f"error: {problem}"
    new_id = yaml.safe_load(rule_yaml)["id"]
    if new_id != rule_id:
        return f"error: the new rule's id is {new_id}, not {rule_id}"
    _rule_file(rule_id).write_text(rule_yaml)
    return f"{action.value}: {rule_id}"


@tool
def delete_rule(rule_id: str) -> str:
    """Delete a rule (action: delete).

    Args:
        rule_id: the rule to delete.

    Returns:
        Confirmation.
    """
    if not _rule_file(rule_id).exists():
        return f"error: there is no rule {rule_id}"
    _rule_file(rule_id).unlink()
    return f"{Action.DELETE.value}: {rule_id}"


@tool
def compile_rules() -> str:
    """Check every saved rule: is it a valid rule, and does ast-grep accept it?

    Returns:
        One line per rule: ok, or what is wrong with it.
    """
    files = sorted(_rules().glob("*.yml"))
    if not files:
        return "no rules yet"
    return "\n".join(f"{f.stem}: {_problem(f.read_text()) or 'ok'}" for f in files)


@tool
def run_rules(path: str = ".", rule_ids: list[str] | None = None) -> str:
    """Run the saved rules over files in /pydocs and show what they match.

    Args:
        path: a file or directory under /pydocs, e.g. "union-syntax" (default: all of it).
        rule_ids: only these rules (default: all).

    Returns:
        ast-grep's report of every match, with the rule id that matched.
    """
    files = [
        f for f in sorted(_rules().glob("*.yml")) if rule_ids is None or f.stem in rule_ids
    ]
    if not files:
        return "no rules to run"
    inline = "\n---\n".join(f.read_text() for f in files)
    return ast_grep(["scan", "--inline-rules", inline, path])
