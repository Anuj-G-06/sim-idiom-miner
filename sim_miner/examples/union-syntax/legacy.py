"""PEP 604 - legacy: typing.Union and typing.Optional."""

from typing import Optional, Union


def describe(value: Optional[Union[int, str]]) -> str:
    if value is None:
        return "nothing"
    if isinstance(value, (int, str)):
        return f"got {value!r}"
    raise TypeError(type(value))


assert describe(None) == "nothing"
assert describe(3) == "got 3"
assert describe("x") == "got 'x'"
