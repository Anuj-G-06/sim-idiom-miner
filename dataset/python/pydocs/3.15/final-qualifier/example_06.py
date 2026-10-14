from typing import Final

RATE: Final = 3000


class Base:
    DEFAULT_ID: Final = 0


RATE = 300  # Error: can't assign to final attribute
Base.DEFAULT_ID = 1  # Error: can't override a final attribute
