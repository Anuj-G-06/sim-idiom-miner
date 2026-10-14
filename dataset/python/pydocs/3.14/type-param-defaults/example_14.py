from typing import reveal_type
from typing import TypeVar

T = TypeVar("T", default=int)


def func(x: int | set[T]) -> T: ...


reveal_type(func(0))  # a type checker may reveal T's default of int here
