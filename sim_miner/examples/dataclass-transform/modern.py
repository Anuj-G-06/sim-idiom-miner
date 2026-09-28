"""PEP 681 - dataclass_transform: mark a decorator as dataclass-like for checkers."""

from typing import dataclass_transform


@dataclass_transform()
def model(cls: type) -> type:
    field_names = list(cls.__annotations__)

    def __init__(self, **kwargs):
        for name in field_names:
            setattr(self, name, kwargs[name])

    cls.__init__ = __init__
    return cls


@model
class User:
    name: str
    age: int


u = User(name="Ada", age=36)
assert (u.name, u.age) == ("Ada", 36)
