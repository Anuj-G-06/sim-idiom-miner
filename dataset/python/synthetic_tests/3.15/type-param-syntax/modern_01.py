"""PEP 695 - inline type parameter syntax for classes, functions and aliases."""

type Pair[T] = tuple[T, T]


class Stack[T]:
    def __init__(self) -> None:
        self.items: list[T] = []

    def push(self, item: T) -> None:
        self.items.append(item)


def first[T](items: list[T]) -> T:
    return items[0]


s = Stack[int]()
s.push(3)
assert first(s.items) == 3
assert Stack.__type_params__[0].__name__ == "T"
