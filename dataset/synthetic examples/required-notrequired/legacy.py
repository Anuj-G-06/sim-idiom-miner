"""PEP 655 - legacy: total=False makes EVERY key optional; 'title' was meant to be required."""

from typing import TypedDict


class Movie(TypedDict, total=False):
    title: str
    year: int


m: Movie = {"title": "Alien"}
assert m["title"] == "Alien"
assert Movie.__required_keys__ == frozenset()   # the intent is lost
