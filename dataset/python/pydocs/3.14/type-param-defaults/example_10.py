from typing import TypeVar

T1 = TypeVar("T1", bound=int)
TypeVar(
    "Invalid", float, str, default=T1
)  # Invalid: upper bound int is incompatible with constraints float or str

T1 = TypeVar("T1", int, str)
TypeVar("AlsoOk", int, str, bool, default=T1)  # Valid
TypeVar(
    "AlsoInvalid", bool, complex, default=T1
)  # Invalid: {bool, complex} is not a superset of {int, str}
