"""PEP 742 - TypeIs: narrowing that informs BOTH branches."""

from typing import TypeIs


def is_str(x: object) -> TypeIs[str]:
    return isinstance(x, str)


def label(x: int | str) -> str:
    if is_str(x):
        return x.upper()
    return str(x + 1)   # checker knows x is int here - TypeGuard could not


assert label("ab") == "AB"
assert label(1) == "2"
