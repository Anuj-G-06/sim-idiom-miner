_empty = object()


def func(x=_empty):
    if x is _empty:  # default argument value
        return 0
    elif x is None:  # argument was provided and it's None
        return 1
    else:
        return x * 2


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


class Reason(Enum):
    timeout = 1
    error = 2


def process(response: Union[str, Reason] = "") -> str:
    if response is Reason.timeout:
        return "TIMEOUT"
    elif response is Reason.error:
        return "ERROR"
    else:
        # response can be only str, all other possible values exhausted
        return "PROCESSED: " + response
