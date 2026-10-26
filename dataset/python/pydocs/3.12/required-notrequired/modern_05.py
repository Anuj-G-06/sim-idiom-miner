class Movie(TypedDict):
    title: Required[str]  # redundant
    year: NotRequired[int]
