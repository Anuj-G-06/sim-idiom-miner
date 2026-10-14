from __future__ import annotations  # for Python 3.7-3.9

from typing_extensions import (
    NotRequired,
    TypedDict,
)  # for Python <3.11 with (Not)Required


class Dog(TypedDict):
    name: str
    owner: NotRequired[str | None]
