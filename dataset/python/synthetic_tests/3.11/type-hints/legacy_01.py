"""PEP 484 - legacy: untyped signature carrying a type comment."""


def mean(values, default=0.0):
    # type: (list, float) -> float
    if not values:
        return default
    return sum(values) / len(values)


assert mean([1.0, 2.0, 3.0]) == 2.0
assert mean([]) == 0.0
