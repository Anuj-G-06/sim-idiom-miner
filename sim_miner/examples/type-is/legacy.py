"""PEP 742 - legacy: TypeGuard narrows only the positive branch."""

from typing import TypeGuard


def is_str(x: object) -> TypeGuard[str]:
    return isinstance(x, str)


def label(x: int | str) -> str:
    if is_str(x):
        return x.upper()
    return str(x)       # checker still thinks x may be str here


assert label("ab") == "AB"
assert label(1) == "1"
