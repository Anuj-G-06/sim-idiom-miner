"""The rule the agent writes: one code shape, and when that shape is idiomatic.

A rule says what the code IS. Whether a match counts as modern or legacy
depends on the Python version: `Optional[X]` is idiomatic from 3.5 until
PEP 604 makes it legacy at 3.10. `verdict_at(version)` derives the side.

The agent edits rules only through four actions, logged in `history`:
add, supersede (set `legacy_from`), widen (new import location), repair
(grammar changed). Whether `body` compiles is checked by ast-grep, a tool
the agent calls, not by this model.
"""
from __future__ import annotations

from typing import Literal

import yaml
from pydantic import BaseModel


class RuleChange(BaseModel):
    action: Literal["add", "supersede", "widen", "repair"]
    at_python: str          # version step, e.g. "3.10"
    reason: str             # the doc entry that triggered it


class Rule(BaseModel):
    rule_id: str
    idiom_id: str
    pep: int
    description: str        # the code shape matched
    modern_from: str        # first version where this form is idiomatic
    legacy_from: str | None = None   # first version where a newer idiom replaces it
    derived_from: list[str]          # doc entries the rule was written from
    body: dict                       # the ast-grep rule config
    history: list[RuleChange] = []

    def verdict_at(self, python: str) -> Literal["modern", "legacy"] | None:
        """modern / legacy at a version, or None if the form does not exist yet."""
        v = _ver(python)
        if v < _ver(self.modern_from):
            return None
        if self.legacy_from and v >= _ver(self.legacy_from):
            return "legacy"
        return "modern"

    def to_yaml(self) -> str:
        meta = self.model_dump(exclude={"rule_id", "body"})
        return yaml.safe_dump({"id": self.rule_id, "language": "python",
                               "metadata": meta, **self.body}, sort_keys=False)

    @classmethod
    def from_yaml(cls, text: str) -> "Rule":
        doc = yaml.safe_load(text)
        body = {k: doc[k] for k in ("rule", "constraints") if k in doc}
        return cls(rule_id=doc["id"], body=body, **doc["metadata"])


def _ver(v: str) -> tuple[int, ...]:
    return tuple(int(p) for p in v.split("."))
