class Movie(TypedDict):
    title: str
    year: NotRequired[Required[int]]  # ERROR
