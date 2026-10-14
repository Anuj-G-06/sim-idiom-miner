from typing import TypedDict


class Movie(TypedDict):
    name: str
    year: int


def foo(**kwargs: Movie) -> None: ...


from typing import Unpack


def foo(**kwargs: Unpack[Movie]) -> None:
    assert_type(kwargs, Movie)  # OK!
