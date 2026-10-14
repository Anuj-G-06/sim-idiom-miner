from typing import TypedDict


class BaseMovie(TypedDict, closed=True):
    name: str


class MovieA(BaseMovie):  # OK, still closed
    pass


class MovieB(BaseMovie, closed=True):  # OK, but redundant
    pass


class MovieC(BaseMovie, closed=False):  # Type checker error
    pass
