from typing import NotRequired
from typing import TypedDict


class Movie(TypedDict, extra_items=int | None):
    name: str


class MovieDetails(TypedDict, extra_items=int | None):
    name: str
    year: NotRequired[int]


details: MovieDetails = {"name": "Kill Bill Vol. 1", "year": 2003}
movie: Movie = details  # Not OK. While 'int' is assignable to 'int | None',
# 'int | None' is not assignable to 'int'


class MovieWithYear(TypedDict, extra_items=int | None):
    name: str
    year: int | None


details: MovieWithYear = {"name": "Kill Bill Vol. 1", "year": 2003}
movie: Movie = details  # Not OK. 'year' is not required in 'Movie',
# but it is required in 'MovieWithYear'
