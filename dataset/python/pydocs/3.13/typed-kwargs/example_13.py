from typing import Unpack
from typing import TypedDict


class Movie(TypedDict):
    name: str
    year: int


def foo(**kwargs: Movie) -> None: ...


from typing import TypedDict


class Book(TypedDict):
    genre: str
    pages: int


TypedDictUnion = Movie | Book


def foo(**kwargs: Unpack[TypedDictUnion]) -> None: ...  # WRONG! Unsupported use


# of a union of
# TypedDicts to type
# **kwargs
