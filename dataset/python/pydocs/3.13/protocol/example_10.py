from typing import NewType, Protocol, Iterator


class Id(Protocol):
    code: int
    secrets: Iterator[bytes]


UserId = NewType("UserId", Id)  # Error, can't provide distinct type
