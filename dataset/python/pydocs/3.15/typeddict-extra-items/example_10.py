from typing import NotRequired
from typing import ReadOnly
from typing import TypedDict


class MovieBase(TypedDict, extra_items=int | None):
    name: str


class MovieRequiredYear(
    MovieBase
):  # Not OK. Required key 'year' is not known to 'MovieBase'
    year: int | None


class MovieNotRequiredYear(
    MovieBase
):  # Not OK. 'int | None' is not consistent with 'int'
    year: NotRequired[int]


class MovieWithYear(MovieBase):  # OK
    year: NotRequired[int | None]


class BookBase(TypedDict, extra_items=ReadOnly[int | str]):
    title: str


class Book(BookBase, extra_items=str):  # OK
    year: int  # OK
