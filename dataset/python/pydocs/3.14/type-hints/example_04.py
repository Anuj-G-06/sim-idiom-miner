from typing import TypeVar, Iterable, Tuple

T = TypeVar("T", int, float, complex)


def inproduct(v: Iterable[Tuple[T, T]]) -> T:
    return sum(x * y for x, y in v)


def dilate(v: Iterable[Tuple[T, T]], scale: T) -> Iterable[Tuple[T, T]]:
    return ((x * scale, y * scale) for x, y in v)


vec = []  # type: Iterable[Tuple[float, float]]
