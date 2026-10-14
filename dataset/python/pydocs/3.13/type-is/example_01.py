from typing import TypeIs, assert_type


def is_str(x: object) -> TypeIs[str]:
    return isinstance(x, str)


def f(x: str | int) -> None:
    if is_str(x):
        assert_type(x, str)
    else:
        assert_type(x, int)
