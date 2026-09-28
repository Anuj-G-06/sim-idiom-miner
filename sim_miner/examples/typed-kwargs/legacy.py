"""PEP 692 - legacy: **kwargs: Any says nothing about allowed keys or their types."""

from typing import Any


def connect(**kwargs: Any) -> str:
    return f"retries={kwargs['retries']} verbose={kwargs['verbose']}"


assert connect(retries=3, verbose=True) == "retries=3 verbose=True"
