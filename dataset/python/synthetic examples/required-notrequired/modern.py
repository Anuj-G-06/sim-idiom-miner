"""PEP 655 - Required / NotRequired: per-key optionality in TypedDicts."""

from typing import NotRequired, Required, TypedDict


class Movie(TypedDict):
    title: Required[str]
    year: NotRequired[int]


m: Movie = {"title": "Alien"}       # year may be omitted
assert "year" not in m
assert Movie.__required_keys__ == frozenset({"title"})
assert Movie.__optional_keys__ == frozenset({"year"})
