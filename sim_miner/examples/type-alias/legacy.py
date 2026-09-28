"""PEP 613 - legacy: bare-assignment alias, indistinguishable from an ordinary constant."""

Vector = list[float]


def norm1(v: Vector) -> float:
    return sum(abs(x) for x in v)


assert norm1([1.0, -2.0]) == 3.0
