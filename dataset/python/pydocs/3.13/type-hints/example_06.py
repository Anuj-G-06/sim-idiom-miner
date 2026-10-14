from typing import TypeVar, Text

AnyStr = TypeVar("AnyStr", Text, bytes)


def concat(x: AnyStr, y: AnyStr) -> AnyStr:
    return x + y
