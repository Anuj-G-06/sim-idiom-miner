"""PEP 695 - legacy: explicit TypeVar declarations plus Generic base."""

from typing import Generic, TypeVar

T = TypeVar("T")


class Stack(Generic[T]):
    def __init__(self) -> None:
        self.items: list[T] = []

    def push(self, item: T) -> None:
        self.items.append(item)


def first(items: list[T]) -> T:
    return items[0]


s = Stack[int]()
s.push(3)
assert first(s.items) == 3
