from typing import NotRequired
from typing import ReadOnly
from typing import TypedDict


class Movie(TypedDict, extra_items=ReadOnly[str | int]):
    name: str


class MovieDetails(TypedDict, extra_items=int):
    name: str
    year: NotRequired[int]


details: MovieDetails = {"name": "Kill Bill Vol. 2", "year": 2004}
movie: Movie = details  # OK. 'int' is assignable to 'str | int'.
