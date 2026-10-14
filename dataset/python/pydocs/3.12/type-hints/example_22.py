from typing import Union
from enum import Enum


class Empty(Enum):
    token = 0


_empty = Empty.token


def func(x: Union[int, None, Empty] = _empty) -> int:

    boom = x * 42  # This fails type check

    if x is _empty:
        return 0
    elif x is None:
        return 1
    else:  # At this point typechecker knows that x can only have type int
        return x * 2
