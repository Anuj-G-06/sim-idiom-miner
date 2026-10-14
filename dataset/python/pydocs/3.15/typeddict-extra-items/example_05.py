from typing import Never
from typing import ReadOnly
from typing import TypedDict


class Movie(TypedDict, extra_items=ReadOnly[str]):
    pass


class MovieClosed(Movie, closed=True):  # OK
    pass


class MovieNever(Movie, extra_items=Never):  # OK, but 'closed=True' is preferred
    pass
