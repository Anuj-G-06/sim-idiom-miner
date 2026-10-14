from typing import TypeVar

TypeVar("Ok", float, str, default=float)  # Valid
TypeVar(
    "Invalid", float, str, default=int
)  # Invalid: expected one of float or str got int
