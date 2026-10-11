"""PEP 692 - precise **kwargs typing with Unpack[TypedDict]."""

from typing import TypedDict, Unpack


class Options(TypedDict):
    retries: int
    verbose: bool


def connect(**kwargs: Unpack[Options]) -> str:
    return f"retries={kwargs['retries']} verbose={kwargs['verbose']}"


assert connect(retries=3, verbose=True) == "retries=3 verbose=True"
