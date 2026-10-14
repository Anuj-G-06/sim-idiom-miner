from typing import Generic
from typing import TypeVar

YieldT = TypeVar("YieldT")
SendT = TypeVar("SendT", default=None)
ReturnT = TypeVar("ReturnT", default=None)


class Generator(Generic[YieldT, SendT, ReturnT]): ...


Generator[int] == Generator[int, None] == Generator[int, None, None]
