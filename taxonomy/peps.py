"""Registry of PEPs relevant to a Python 3.10-3.14 codebase.

TITLES AND VERSIONS ARE NOT HAND-MAINTAINED. They are read from
`peps_index.json`, vendored verbatim from https://peps.python.org/api/peps.json
(738 PEPs). Only two things are curated here: *which* PEPs are relevant to this
analysis, and their `category`/`kind` grouping - editorial judgements the
official index does not encode.

This matters. An earlier hand-written version of this file had PEP 3119 at
Python 2.6 (actually 3.0) and PEP 594 at 3.13 (actually 3.11) - the latter
lands in the wrong usability bucket entirely.

`python_version` is the release in which the feature became available *without*
a `__future__` import, and drives the `usable` flag: DSPy declares
`requires-python = ">=3.10,<3.15"`, so anything introduced after 3.10 cannot be
used unconditionally and its *absence* is correct rather than a defect.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

# The lowest interpreter the project promises to support (from pyproject.toml).
PROJECT_PYTHON_FLOOR = (3, 10)

_INDEX_PATH = Path(__file__).with_name("peps_index.json")
_INDEX: dict[str, dict] = json.loads(_INDEX_PATH.read_text(encoding="utf-8")) if _INDEX_PATH.exists() else {}

# Official titles carry reStructuredText markup: ``X | Y``, \*\*kwargs
_RST = re.compile(r"``|\\(?=[*_`])")


def _clean(title: str) -> str:
    return _RST.sub("", title).strip()


def _parse_version(raw: str | None) -> tuple[int, ...] | None:
    """Official python_version may be '3.10' or a list like '2.4, 2.5, 2.6'."""
    if not raw:
        return None
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    best: tuple[int, ...] | None = None
    for p in parts:
        try:
            v = tuple(int(x) for x in p.split("."))
        except ValueError:
            continue
        if best is None or v > best:
            best = v
    return best


@dataclass(frozen=True)
class Pep:
    number: int
    category: str
    kind: str  # style | typing | syntax | stdlib | packaging | process | runtime

    @cached_property
    def _record(self) -> dict:
        return _INDEX.get(str(self.number), {})

    @property
    def title(self) -> str:
        return _clean(self._record.get("title", f"PEP {self.number}"))

    @property
    def status(self) -> str:
        return self._record.get("status") or ""

    @property
    def python_version(self) -> str:
        return self._record.get("python_version") or ""

    @property
    def version_tuple(self) -> tuple[int, ...] | None:
        return _parse_version(self._record.get("python_version"))

    @property
    def label(self) -> str:
        return f"PEP {self.number}"

    @property
    def url(self) -> str:
        return f"https://peps.python.org/pep-{self.number:04d}/"

    @property
    def usable(self) -> bool:
        """True if available on every interpreter the project supports."""
        vt = self.version_tuple
        return True if vt is None else vt <= PROJECT_PYTHON_FLOOR

    @property
    def in_official_index(self) -> bool:
        return bool(self._record)


def _p(number: int, category: str, kind: str) -> Pep:
    return Pep(number, category, kind)


# ---------------------------------------------------------------------------
# Style / documentation / philosophy
# ---------------------------------------------------------------------------
_STYLE = [
    _p(8, "style", "style"),
    _p(20, "philosophy", "process"),
    _p(257, "documentation", "style"),
    _p(328, "imports", "style"),
]

# ---------------------------------------------------------------------------
# Core language idioms available at or below the 3.10 floor
# ---------------------------------------------------------------------------
_CORE = [
    _p(202, "comprehensions", "syntax"),
    _p(234, "iteration", "syntax"),
    _p(255, "iteration", "syntax"),
    _p(289, "comprehensions", "syntax"),
    _p(308, "control-flow", "syntax"),
    _p(318, "functions", "syntax"),
    _p(343, "resource-management", "syntax"),
    _p(428, "filesystem", "stdlib"),
    _p(435, "classes", "stdlib"),
    _p(448, "unpacking", "syntax"),
    _p(492, "async", "syntax"),
    _p(498, "strings", "syntax"),
    _p(515, "literals", "syntax"),
    _p(525, "async", "syntax"),
    _p(530, "async", "syntax"),
    _p(557, "classes", "stdlib"),
    _p(563, "typing", "syntax"),
    _p(570, "signatures", "syntax"),
    _p(572, "control-flow", "syntax"),
    _p(584, "collections", "stdlib"),
    _p(615, "datetime", "stdlib"),
    _p(616, "strings", "stdlib"),
    _p(3102, "signatures", "syntax"),
    _p(3119, "classes", "stdlib"),
    _p(3134, "exceptions", "syntax"),
    _p(3135, "classes", "syntax"),
]

# ---------------------------------------------------------------------------
# Typing PEPs
# ---------------------------------------------------------------------------
_TYPING = [
    _p(3107, "typing", "syntax"),
    _p(484, "typing", "typing"),
    _p(526, "typing", "syntax"),
    _p(544, "typing", "typing"),
    _p(585, "typing", "typing"),
    _p(586, "typing", "typing"),
    _p(589, "typing", "typing"),
    _p(591, "typing", "typing"),
    _p(593, "typing", "typing"),
    _p(604, "typing", "typing"),
    _p(612, "typing", "typing"),
    _p(613, "typing", "typing"),
    _p(647, "typing", "typing"),
]

# ---------------------------------------------------------------------------
# Python 3.10 - the project's floor. Usable.
# ---------------------------------------------------------------------------
_PY310 = [
    _p(618, "iteration", "stdlib"),
    _p(634, "control-flow", "syntax"),
    _p(635, "control-flow", "process"),
    _p(636, "control-flow", "process"),
]

# ---------------------------------------------------------------------------
# Python 3.11+ - NOT usable unconditionally by this project.
# Absence of these is correct, not a defect. See limitation #6.
# ---------------------------------------------------------------------------
_PY311_PLUS = [
    _p(594, "stdlib", "stdlib"),
    _p(646, "typing", "typing"),
    _p(649, "typing", "syntax"),
    _p(654, "exceptions", "syntax"),
    _p(655, "typing", "typing"),
    _p(673, "typing", "typing"),
    _p(675, "typing", "typing"),
    _p(678, "exceptions", "stdlib"),
    _p(680, "stdlib", "stdlib"),
    _p(681, "typing", "typing"),
    _p(688, "stdlib", "stdlib"),
    _p(692, "typing", "typing"),
    _p(695, "typing", "syntax"),
    _p(696, "typing", "typing"),
    _p(698, "typing", "typing"),
    _p(701, "strings", "syntax"),
    _p(702, "typing", "typing"),
    _p(703, "runtime", "runtime"),
    _p(742, "typing", "typing"),
    _p(749, "typing", "syntax"),
    _p(750, "strings", "syntax"),
    _p(758, "exceptions", "syntax"),
    _p(765, "control-flow", "syntax"),
]

# ---------------------------------------------------------------------------
# Packaging - relevant because the project ships a pyproject.toml
# ---------------------------------------------------------------------------
_PACKAGING = [
    _p(440, "packaging", "packaging"),
    _p(508, "packaging", "packaging"),
    _p(517, "packaging", "packaging"),
    _p(518, "packaging", "packaging"),
    _p(621, "packaging", "packaging"),
]

ALL_PEPS: list[Pep] = _STYLE + _CORE + _TYPING + _PY310 + _PY311_PLUS + _PACKAGING
BY_NUMBER: dict[int, Pep] = {p.number: p for p in ALL_PEPS}


def get(number: int) -> Pep | None:
    return BY_NUMBER.get(number)


def title_for(number: int) -> str:
    p = BY_NUMBER.get(number)
    if p:
        return p.title
    rec = _INDEX.get(str(number))
    return _clean(rec["title"]) if rec else ""


def index_available() -> bool:
    return bool(_INDEX)
