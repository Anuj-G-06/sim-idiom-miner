from typing import Never
from typing import TypedDict


class MovieClosed(TypedDict, extra_items=Never):
    name: str
