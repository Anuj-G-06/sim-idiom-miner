"""PEP 593 - Annotated: metadata attached to a type, recoverable at runtime."""

from typing import Annotated, get_type_hints


class Range:
    def __init__(self, lo: int, hi: int) -> None:
        self.lo, self.hi = lo, hi


def volume(level: Annotated[int, Range(0, 11)]) -> int:
    return level


hints = get_type_hints(volume, include_extras=True)
meta = hints["level"].__metadata__[0]
assert (meta.lo, meta.hi) == (0, 11)
assert volume(11) == 11
