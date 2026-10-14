from typing import NotRequired, TypedDict


class Dog(TypedDict):
    name: str
    owner: NotRequired[str | None]
