"""The rule the agent writes: one code shape, and when that shape is idiomatic.

A rule says what the code IS. Whether a match counts as modern or legacy
depends on the Python version: `Optional[X]` is idiomatic from 3.5 until
PEP 604 makes it legacy at 3.10. `verdict_at(version)` derives the side.

The agent changes rules only through the five `Action`s: add, delete,
extend (match more spellings or import locations), repair (the grammar
changed), supersede (set `legacy_from`). Whether `body` compiles is checked
by ast-grep, a tool the agent calls, not by this model.

Versions and PEPs are enums too, so a rule can only name a real Python 3
release and one of the taxonomy's PEPs (tests/test_rule_model.py checks the
PEP list against dataset/python/idioms).
"""

from __future__ import annotations

from enum import StrEnum, auto
from typing import Literal

import yaml
from pydantic import BaseModel


class Action(StrEnum):
    """Every change the agent can make to its rules."""

    ADD = auto()
    DELETE = auto()
    EXTEND = auto()
    REPAIR = auto()
    SUPERSEDE = auto()


class PythonVersion(StrEnum):
    """Python 3 releases.

    StrEnum's default `_generate_next_value_` returns the LOWERCASED MEMBER
    NAME, so plain `auto()` made `PY3_10` the string `"py3_10"`. Every
    consumer wants `"3.10"`: `_ver` splits it on ".", `verdict_at` orders
    versions by it, `to_yaml` writes it, and a rule file names it. The
    generator below is what makes `auto()` mean the release number.
    """

    @staticmethod
    def _generate_next_value_(name, start, count, last_values):
        return name[2:].replace("_", ".")        # PY3_10 -> "3.10"

    PY3_0 = auto()
    PY3_1 = auto()
    PY3_2 = auto()
    PY3_3 = auto()
    PY3_4 = auto()
    PY3_5 = auto()
    PY3_6 = auto()
    PY3_7 = auto()
    PY3_8 = auto()
    PY3_9 = auto()
    PY3_10 = auto()
    PY3_11 = auto()
    PY3_12 = auto()
    PY3_13 = auto()
    PY3_14 = auto()
    PY3_15 = auto()


class Pep(StrEnum):
    """The PEPs the taxonomy's idioms come from.

    Same trap as PythonVersion: plain `auto()` made `PEP_604` the string
    `"pep_604"`, and `tests/test_rule_model.py` does `int(p.value)`.
    """

    @staticmethod
    def _generate_next_value_(name, start, count, last_values):
        return name.removeprefix("PEP_")            # PEP_604 -> "604"

    PEP_8 = auto()
    PEP_484 = auto()
    PEP_487 = auto()
    PEP_498 = auto()
    PEP_515 = auto()
    PEP_525 = auto()
    PEP_526 = auto()
    PEP_544 = auto()
    PEP_553 = auto()
    PEP_557 = auto()
    PEP_567 = auto()
    PEP_570 = auto()
    PEP_572 = auto()
    PEP_584 = auto()
    PEP_585 = auto()
    PEP_586 = auto()
    PEP_589 = auto()
    PEP_591 = auto()
    PEP_593 = auto()
    PEP_597 = auto()
    PEP_604 = auto()
    PEP_612 = auto()
    PEP_613 = auto()
    PEP_615 = auto()
    PEP_616 = auto()
    PEP_634 = auto()
    PEP_636 = auto()
    PEP_646 = auto()
    PEP_647 = auto()
    PEP_649 = auto()
    PEP_654 = auto()
    PEP_655 = auto()
    PEP_661 = auto()
    PEP_673 = auto()
    PEP_675 = auto()
    PEP_678 = auto()
    PEP_681 = auto()
    PEP_688 = auto()
    PEP_692 = auto()
    PEP_695 = auto()
    PEP_696 = auto()
    PEP_698 = auto()
    PEP_701 = auto()
    PEP_702 = auto()
    PEP_705 = auto()
    PEP_706 = auto()
    PEP_728 = auto()
    PEP_742 = auto()
    PEP_747 = auto()
    PEP_750 = auto()
    PEP_758 = auto()
    PEP_798 = auto()
    PEP_800 = auto()
    PEP_810 = auto()
    PEP_814 = auto()


class RuleChange(BaseModel):
    action: Action
    at_python: PythonVersion  # version step
    reason: str  # the doc entry that triggered it


class Rule(BaseModel):
    rule_id: str
    idiom_id: str
    pep: Pep
    description: str  # the code shape matched
    modern_from: PythonVersion  # first version where this form is idiomatic
    # first version where a newer idiom replaces it
    legacy_from: PythonVersion | None = None
    derived_from: list[str]  # doc entries the rule was written from
    body: dict  # the ast-grep rule config
    history: list[RuleChange] = []

    def verdict_at(
        self, python: PythonVersion | str
    ) -> Literal["modern", "legacy"] | None:
        """modern / legacy at a version, or None if the form does not exist yet."""
        v = _ver(python)
        if v < _ver(self.modern_from):
            return None
        if self.legacy_from and v >= _ver(self.legacy_from):
            return "legacy"
        return "modern"

    def to_yaml(self) -> str:
        meta = self.model_dump(mode="json", exclude={"rule_id", "body"})
        return yaml.safe_dump(
            {"id": self.rule_id, "language": "python", "metadata": meta, **self.body},
            sort_keys=False,
        )

    @classmethod
    def from_yaml(cls, text: str) -> "Rule":
        doc = yaml.safe_load(text)
        body = {k: doc[k] for k in ("rule", "constraints", "utils") if k in doc}
        return cls(rule_id=doc["id"], body=body, **doc["metadata"])


def _ver(v: PythonVersion | str) -> tuple[int, ...]:
    return tuple(int(p) for p in PythonVersion(v).value.split("."))
