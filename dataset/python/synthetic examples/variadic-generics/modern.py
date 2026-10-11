"""PEP 646 - variadic generics: TypeVarTuple for shape-typed containers."""

from typing import Generic, TypeVarTuple

Ts = TypeVarTuple("Ts")


class Array(Generic[*Ts]):
    def __init__(self, *shape: *Ts) -> None:
        self.shape = shape


arr: Array[int, int] = Array(2, 3)
assert arr.shape == (2, 3)
