"""PEP 647 - user-defined type guards (see PEP 742's TypeIs for the successor)."""

from typing import TypeGuard


def all_strings(items: list[object]) -> TypeGuard[list[str]]:
    return all(isinstance(i, str) for i in items)


data: list[object] = ["a", "b"]
if all_strings(data):
    assert ",".join(data) == "a,b"  # checker treats data as list[str] here
else:
    raise AssertionError("guard should have passed")
