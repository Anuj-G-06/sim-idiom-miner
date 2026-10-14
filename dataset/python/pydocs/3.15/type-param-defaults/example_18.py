YieldT = TypeVar("YieldT", default=Any)
SendT = TypeVar("SendT", default=Any)
ReturnT = TypeVar("ReturnT")


class Coroutine(Generic[YieldT, SendT, ReturnT]): ...


Coroutine[int] == Coroutine[Any, Any, int]
