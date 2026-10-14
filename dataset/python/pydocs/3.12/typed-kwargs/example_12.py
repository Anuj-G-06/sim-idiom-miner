from typing import TypedDict


class Movie(TypedDict):
    name: str
    year: int


def foo(**kwargs: Movie) -> None: ...


from typing import Unpack


def foo(name: str, year: int): ...  # Preferred way.
def foo(**kwargs: Unpack[Movie]): ...
