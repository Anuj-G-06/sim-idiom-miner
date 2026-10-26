class Movie(TypedDict):  # implicitly total=True
    title: str
    year: NotRequired[int]
