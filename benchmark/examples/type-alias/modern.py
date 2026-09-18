"""PEP 613 - explicit TypeAlias (itself superseded by PEP 695's `type` statement)."""

from typing import TypeAlias

Vector: TypeAlias = list[float]


def norm1(v: Vector) -> float:
    return sum(abs(x) for x in v)


assert norm1([1.0, -2.0]) == 3.0
