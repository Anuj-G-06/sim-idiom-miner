"""PEP 484 - Type Hints. Modern: annotated signatures."""


def mean(values: list[float], default: float = 0.0) -> float:
    if not values:
        return default
    return sum(values) / len(values)


assert mean([1.0, 2.0, 3.0]) == 2.0
assert mean([]) == 0.0
