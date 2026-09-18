"""PEP 589 - TypedDict: per-key types for heterogeneous dicts."""

from typing import TypedDict


class Movie(TypedDict):
    title: str
    year: int


movie: Movie = {"title": "Blade Runner", "year": 1982}
assert movie["year"] == 1982
assert Movie.__annotations__["title"] is str
