from typing import TypedDict


class Movie(TypedDict):
    name: str
    year: int


def foo(**kwargs: Movie) -> None: ...


from typing import Unpack


def foo(name, **kwargs: Unpack[Movie]) -> None: ...  # WRONG! "name" will


# always bind to the
# first parameter.


def foo(name, /, **kwargs: Unpack[Movie]) -> None: ...  # OK! "name" is a


# positional-only parameter,
# so **kwargs can contain
# a "name" keyword.
