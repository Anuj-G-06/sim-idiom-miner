from typing import reveal_type
from typing import Generic
from dataclasses import dataclass
from typing import TypeVar

T = TypeVar("T", default=int)  # This means that if no type is specified T = int


@dataclass
class Box(Generic[T]):
    value: T | None = None


reveal_type(Box())  # type is Box[int]
reveal_type(Box(value="Hello World!"))  # type is Box[str]
