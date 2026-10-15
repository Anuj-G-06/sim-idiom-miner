from __future__ import annotations
from typing import TypedDict
class D(TypedDict):
    E: TypedDict("E", foo="int", total=False)
