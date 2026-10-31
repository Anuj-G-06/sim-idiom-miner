"""The rule-writing agent: one run per Python release, inside that release's image.

The agent starts from the previous release's rules in /rules, reads the
release's PEPs and examples in /pydocs, and changes the rules with its tools.
Every tool call is appended to LOG_FILE; that log is the record of what the
agent changed, and why, at each release.

    PYTHON_VERSION   the release, e.g. "3.12" (set in the image)
    MODEL_ID         Bedrock model, default moonshot.kimi-k2-thinking
    AWS_REGION       default us-east-1
    MAX_TOKENS       the model's output cap per reply (default: Bedrock's own,
                     too small for Claude models)
    LOG_FILE         default /logs/tool_calls.jsonl

    python -m sim_miner.agent.rule_writer
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from strands import Agent
from strands.agent.conversation_manager import SummarizingConversationManager
from strands.hooks import AfterToolCallEvent, HookProvider, HookRegistry
from strands.models import BedrockModel
from strands.vended_tools.notebook import notebook

from sim_miner.agent.rule_tools import (
    add_rule,
    compile_rules,
    delete_rule,
    evaluate_rules,
    modify_rule,
    run_rules,
)
from sim_miner.agent.run_tools import _pydocs, _rules, ast_grep, file_read, python_tool

SYSTEM_PROMPT = (Path(__file__).parent / "system_prompt.txt").read_text()
TOOLS = [
    file_read,
    python_tool,
    ast_grep,
    notebook,
    add_rule,
    modify_rule,
    delete_rule,
    compile_rules,
    run_rules,
    evaluate_rules,
]


class ToolCallLog(HookProvider):
    """Appends every tool call (input, result, status) to a JSONL file, with the
    tokens the run has used so far."""

    def __init__(self, path: Path):
        self.path = path

    def register_hooks(self, registry: HookRegistry, **kwargs) -> None:
        registry.add_callback(AfterToolCallEvent, self.log)

    def log(self, event: AfterToolCallEvent) -> None:
        result = event.result or {}
        entry = {
            "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "python": os.environ["PYTHON_VERSION"],
            "tool": event.tool_use["name"],
            "input": event.tool_use["input"],
            "status": result.get("status"),
            "result": "\n".join(c.get("text", "") for c in result.get("content", [])),
            "usage": dict(event.agent.event_loop_metrics.accumulated_usage),
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a") as f:
            f.write(json.dumps(entry) + "\n")


def task(version: str) -> str:
    """The run's instruction: the release, its idioms, and the rules so far."""
    idioms = json.loads((_pydocs() / "manifest.json").read_text())["idioms"]
    listed = "\n".join(f"- {i} (PEP {e['pep']})" for i, e in idioms.items())
    rules = sorted(f.stem for f in _rules().glob("*.yml"))
    have = (
        f"/rules holds {len(rules)} rules from earlier releases."
        if rules
        else "There are no rules yet: this is the first release you work on."
    )
    return (
        f"Python {version} has just been released. These are its idioms:\n\n"
        f"{listed}\n\n"
        f"Python's own documentation for this release, including What's New, is in "
        f"/pydocs/docs.\n\n"
        f"{have} Bring the rule set up to date for Python {version}: every form of "
        "every idiom above should have a correct rule; an idiom whose PEP "
        "replaces no older form gets no legacy rule. Add, extend, repair, "
        "supersede or delete rules as this release requires."
    )


def build() -> Agent:
    model = BedrockModel(
        model_id=os.environ.get("MODEL_ID", "moonshot.kimi-k2-thinking"),
        region_name=os.environ.get("AWS_REGION", "us-east-1"),
        max_tokens=int(os.environ["MAX_TOKENS"]) if os.environ.get("MAX_TOKENS") else None,
    )
    return Agent(
        model=model,
        system_prompt=SYSTEM_PROMPT,
        tools=TOOLS,
        conversation_manager=SummarizingConversationManager(pin_first=1),
        hooks=[ToolCallLog(Path(os.environ.get("LOG_FILE", "/logs/tool_calls.jsonl")))],
    )


def main() -> int:
    agent = build()
    print(f"model {agent.model.config['model_id']}, max_tokens {agent.model.config.get('max_tokens')}")
    try:
        print(agent(task(os.environ["PYTHON_VERSION"])))
    finally:
        print(f"usage {json.dumps(agent.event_loop_metrics.accumulated_usage)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
