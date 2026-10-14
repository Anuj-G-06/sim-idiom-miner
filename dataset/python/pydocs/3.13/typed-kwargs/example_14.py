from typing import Unpack
from typing import NotRequired
from typing import TypedDict


class Movie(TypedDict):
    title: str
    year: NotRequired[int]


from typing import TypedDict


class Book(TypedDict):
    genre: str
    pages: int


TypedDictUnion = Movie | Book


def foo(**kwargs: Unpack[TypedDictUnion]) -> None: ...  # WRONG! Unsupported use


# of a union of
# TypedDicts to type
# **kwargs

from typing import TypedDict


class Movie(TypedDict):
    name: str
    year: int


def foo(**kwargs: Movie) -> None: ...


from typing import Unpack
from typing import overload


@overload
def foo(**kwargs: Unpack[Movie]): ...


@overload
def foo(**kwargs: Unpack[Book]): ...
