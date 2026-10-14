from typing import TypedDict


class Movie(TypedDict):
    name: str
    year: int


def foo(**kwargs: Movie) -> None: ...


from typing import Unpack


def src(**kwargs): ...
def dest(**kwargs: Unpack[Movie]): ...


dest = src  # OK!
