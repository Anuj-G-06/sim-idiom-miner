"""PEP 604 - unions as X | Y, in annotations and at runtime."""


def describe(value: int | str | None) -> str:
    if value is None:
        return "nothing"
    if isinstance(value, int | str):
        return f"got {value!r}"
    raise TypeError(type(value))


assert describe(None) == "nothing"
assert describe(3) == "got 3"
assert describe("x") == "got 'x'"
