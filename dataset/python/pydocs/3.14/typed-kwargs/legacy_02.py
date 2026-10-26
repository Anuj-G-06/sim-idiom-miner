class Movie(TypedDict):
    name: str
    year: int

def foo(**kwargs: Movie) -> None: ...
