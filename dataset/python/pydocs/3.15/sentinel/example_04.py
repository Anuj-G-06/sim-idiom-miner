from typing import assert_type

MISSING = sentinel("MISSING")


def foo(value: int | MISSING) -> None:
    if value is MISSING:
        assert_type(value, MISSING)
    else:
        assert_type(value, int)
