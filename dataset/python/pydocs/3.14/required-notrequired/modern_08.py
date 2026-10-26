class _MovieBase(TypedDict):
    title: str

class Movie(_MovieBase):
    year: NotRequired[int]
