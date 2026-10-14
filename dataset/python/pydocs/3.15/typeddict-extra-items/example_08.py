class MovieNoExtra(TypedDict):
    name: str


class MovieExtra(TypedDict, extra_items=int):
    name: str


def f(**kwargs: Unpack[MovieNoExtra]) -> None: ...
def g(**kwargs: Unpack[MovieExtra]) -> None: ...


# Should be equivalent to:
def f(*, name: str) -> None: ...
def g(*, name: str, **kwargs: int) -> None: ...


f(name="No Country for Old Men", year=2007)  # Not OK. Unrecognized item
g(name="No Country for Old Men", year=2007)  # OK
