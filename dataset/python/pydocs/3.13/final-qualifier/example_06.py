from typing import Final

RATE: Final = 3000


class Base:
    DEFAULT_ID: Final = 0


RATE = 300  # Error: can't assign to final attribute
Base.DEFAULT_ID = 1  # Error: can't override a final attribute

from typing import Final


class Window:
    BORDER_WIDTH: Final = 2.5
    ...


class ListView(Window):
    BORDER_WIDTH = 3  # Error: can't override a final attribute


class ImmutablePoint:
    x: Final[int]
    y: Final[int]  # Error: final attribute without an initializer

    def __init__(self) -> None:
        self.x = 1  # Good
