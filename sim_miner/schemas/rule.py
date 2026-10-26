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

    PY3_0 = "3.0"
    PY3_1 = "3.1"
    PY3_2 = "3.2"
    PY3_3 = "3.3"
    PY3_4 = "3.4"
    PY3_5 = "3.5"
    PY3_6 = "3.6"
    PY3_7 = "3.7"
    PY3_8 = "3.8"
    PY3_9 = "3.9"
    PY3_10 = "3.10"
    PY3_11 = "3.11"
    PY3_12 = "3.12"
    PY3_13 = "3.13"
    PY3_14 = "3.14"
    PY3_15 = "3.15"


class Pep(StrEnum):
    """The PEPs the taxonomy's idioms come from.

    Same trap as PythonVersion: plain `auto()` made `PEP_604` the string
    `"pep_604"`, and `tests/test_rule_model.py` does `int(p.value)`.
    """

    @staticmethod
    def _generate_next_value_(name, start, count, last_values):
        return name.removeprefix("PEP_")            # PEP_604 -> "604"

    PEP_484 = "484"
    PEP_487 = "487"
    PEP_498 = "498"
    PEP_515 = "515"
    PEP_525 = "525"
    PEP_526 = "526"
    PEP_544 = "544"
    PEP_553 = "553"
    PEP_557 = "557"
    PEP_567 = "567"
    PEP_570 = "570"
    PEP_572 = "572"
    PEP_584 = "584"
    PEP_585 = "585"
    PEP_586 = "586"
    PEP_589 = "589"
    PEP_591 = "591"
    PEP_593 = "593"
    PEP_597 = "597"
    PEP_604 = "604"
    PEP_612 = "612"
    PEP_613 = "613"
    PEP_615 = "615"
    PEP_616 = "616"
    PEP_634 = "634"
    PEP_636 = "636"
    PEP_646 = "646"
    PEP_647 = "647"
    PEP_649 = "649"
    PEP_654 = "654"
    PEP_655 = "655"
    PEP_661 = "661"
    PEP_673 = "673"
    PEP_675 = "675"
    PEP_678 = "678"
    PEP_681 = "681"
    PEP_688 = "688"
    PEP_692 = "692"
    PEP_695 = "695"
    PEP_696 = "696"
    PEP_698 = "698"
    PEP_701 = "701"
    PEP_702 = "702"
    PEP_705 = "705"
    PEP_706 = "706"
    PEP_728 = "728"
    PEP_742 = "742"
    PEP_747 = "747"
    PEP_750 = "750"
    PEP_758 = "758"
    PEP_798 = "798"
    PEP_800 = "800"
    PEP_810 = "810"
    PEP_814 = "814"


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
