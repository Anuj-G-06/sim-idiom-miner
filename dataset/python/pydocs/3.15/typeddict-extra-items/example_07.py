from typing import TypedDict


class Movie(TypedDict, extra_items=int):
    name: str


def f(movie: Movie) -> None:
    del movie["name"]  # Not OK. The value type of 'name' is 'Required[str]'
    del movie["year"]  # OK. The value type of 'year' is 'NotRequired[int]'
