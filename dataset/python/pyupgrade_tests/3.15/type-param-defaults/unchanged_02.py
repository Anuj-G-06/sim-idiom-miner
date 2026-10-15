from __future__ import annotations
from collections.abc import Generator
def f() -> Generator[int, int, None]: yield 1
def g() -> Generator[int, int, int]: yield 1
