from typing import TypeVar, Sized

ST = TypeVar("ST", bound=Sized)


def longer(x: ST, y: ST) -> ST:
    if len(x) > len(y):
        return x
    else:
        return y


longer([1], [1, 2])  # ok, return type List[int]
longer({1}, {1, 2})  # ok, return type Set[int]
longer([1], {1, 2})  # ok, return type Collection[int]
