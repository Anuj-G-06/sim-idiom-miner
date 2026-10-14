from typing import TypedDict


class Movie(TypedDict):
    name: str
    year: int


class EmptyDict(TypedDict):
    pass
