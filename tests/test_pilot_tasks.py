"""The pilot's classifiers label known modern and legacy completions correctly."""

import ast

import pytest

# `sim_miner/analysis/pilot_tasks.py` was never committed: .gitignore line 8 is
# `sim_miner/analysis/`, so it only ever existed on its author's disk, and the
# package holds a 0-byte __init__.py. This file is therefore the ONLY surviving
# specification of the pilot classifier, which makes it worth keeping rather
# than deleting: it pins six tasks, a three-way modern/legacy/other label and a
# leakage guard. Skipped, not deleted, until the module is restored.
pytest.importorskip("sim_miner.analysis.pilot_tasks",
                    reason="sim_miner/analysis/pilot_tasks.py was never committed")

from sim_miner.analysis.pilot_tasks import TASKS

BY_ID = {t.task_id: t for t in TASKS}

CASES = [
    (
        "union",
        "def find_email(users: dict[str, str], name: str) -> str | None: ...",
        "modern",
    ),
    (
        "union",
        "from typing import Optional\ndef find_email(users, name) -> Optional[str]: ...",
        "legacy",
    ),
    ("union", "def find_email(users, name) -> 'str | None': ...", "modern"),
    ("union", "def find_email(users, name) -> str: ...", "other"),
    (
        "self",
        "from typing import Self\nclass QueryBuilder:\n    def where(self, c: str) -> Self: ...",
        "modern",
    ),
    (
        "self",
        "from typing import TypeVar\nT = TypeVar('T', bound='QueryBuilder')\n"
        "class QueryBuilder:\n    def where(self: T, c: str) -> T: ...",
        "legacy",
    ),
    (
        "self",
        "class QueryBuilder:\n    def where(self, c: str) -> 'QueryBuilder': ...",
        "legacy",
    ),
    ("type-params", "class Stack[T]:\n    pass", "modern"),
    (
        "type-params",
        "from typing import Generic, TypeVar\nT = TypeVar('T')\n"
        "class Stack(Generic[T]):\n    pass",
        "legacy",
    ),
    ("type-params", "class Stack:\n    pass", "other"),
    (
        "override",
        "from typing import override\nclass Circle:\n    @override\n    def area(self) -> float: ...",
        "modern",
    ),
    ("override", "class Circle:\n    def area(self) -> float: ...", "legacy"),
    (
        "deprecated",
        "from warnings import deprecated\n@deprecated('use fetch')\ndef get(url): ...",
        "modern",
    ),
    (
        "deprecated",
        "import warnings\ndef get(url):\n    warnings.warn('x', DeprecationWarning, stacklevel=2)",
        "legacy",
    ),
    (
        "deprecated",
        "import warnings\ndef get(url):\n    warnings.warn('x', category=DeprecationWarning)",
        "legacy",
    ),
    (
        "typeis",
        "from typing import TypeIs\ndef is_text(value: int | str) -> TypeIs[str]: ...",
        "modern",
    ),
    (
        "typeis",
        "from typing import TypeGuard\ndef is_text(value) -> TypeGuard[str]: ...",
        "legacy",
    ),
    ("typeis", "def is_text(value) -> bool: ...", "other"),
]


@pytest.mark.parametrize("task_id, code, expected", CASES)
def test_classifier(task_id, code, expected):
    label, _ = BY_ID[task_id].classify(ast.parse(code))
    assert label == expected


def test_no_prefix_names_either_form():
    # The default condition must not give the answer away.
    banned = {
        "union": ("Optional", "| None"),
        "self": ("Self", "TypeVar"),
        "type-params": ("Generic", "[T]"),
        "override": ("@override",),
        "deprecated": ("@deprecated", "warnings.warn"),
        "typeis": ("TypeIs", "TypeGuard"),
    }
    for t in TASKS:
        for word in banned[t.task_id]:
            assert word not in t.prefix, (t.task_id, word)


def test_every_prefix_parses():
    for t in TASKS:
        ast.parse(t.prefix)


def test_probe_grading_needs_the_right_version():
    from sim_miner.analysis.pilot_tasks import probe_knows

    t = BY_ID["typeis"]  # since 3.13
    assert probe_knows(t, "TypeIs narrows both branches; added in Python 3.13.")
    assert not probe_knows(t, "Added in Python 3.12.")
    assert not probe_knows(t, "Added in 3.130.")
    assert not probe_knows(t, "UNKNOWN")
