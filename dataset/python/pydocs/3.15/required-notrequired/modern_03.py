class Movie(TypedDict, total=False):
    title: Required[str]
    year: int
