"""PEP 696 - defaults for type parameters."""

type Row[T = str] = dict[str, T]


class Box[T = int]:
    def __init__(self, value: T) -> None:
        self.value = value


assert Box.__type_params__[0].__default__ is int
assert Box(3).value == 3
