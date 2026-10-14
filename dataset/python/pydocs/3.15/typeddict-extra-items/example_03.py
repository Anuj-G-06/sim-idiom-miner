from typing import ReadOnly
from typing import TypedDict


class MovieBase(TypedDict, extra_items=ReadOnly[int | None]):
    name: str


class Movie(MovieBase):
    year: int


a: Movie = {
    "name": "Blade Runner",
    "year": None,
}  # Not OK. 'None' is incompatible with 'int'
b: Movie = {
    "name": "Blade Runner",
    "year": 1982,
    "other_extra_key": None,
}  # OK
