"""PEP 612 - ParamSpec: decorators that preserve the wrapped signature."""

from typing import Callable, ParamSpec, TypeVar

P = ParamSpec("P")
T = TypeVar("T")

calls: list[str] = []


def logged(func: Callable[P, T]) -> Callable[P, T]:
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
        calls.append(func.__name__)
        return func(*args, **kwargs)

    return wrapper


@logged
def add(a: int, b: int) -> int:
    return a + b


assert add(2, b=3) == 5
assert calls == ["add"]
