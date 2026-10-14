"""PEP 612 - legacy: Callable[..., T] erases the wrapped function's signature."""

from typing import Any, Callable, TypeVar

T = TypeVar("T")

calls: list[str] = []


def logged(func: Callable[..., T]) -> Callable[..., T]:
    def wrapper(*args: Any, **kwargs: Any) -> T:
        calls.append(func.__name__)
        return func(*args, **kwargs)

    return wrapper


@logged
def add(a: int, b: int) -> int:
    return a + b


assert add(2, b=3) == 5
assert calls == ["add"]
