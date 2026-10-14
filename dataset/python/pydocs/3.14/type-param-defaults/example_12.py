from typing import TypeVar

TypeVar("Ok", bound=float, default=int)  # Valid
TypeVar(
    "Invalid", bound=str, default=int
)  # Invalid: the bound and default are incompatible
