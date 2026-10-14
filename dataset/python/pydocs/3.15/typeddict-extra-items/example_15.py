from typing import TypedDict


class MovieExtraInt(TypedDict, extra_items=int):
    name: str


class MovieExtraStr(TypedDict, extra_items=str):
    name: str


extra_int: MovieExtraInt = {"name": "No Country for Old Men", "year": 2007}
extra_str: MovieExtraStr = {"name": "No Country for Old Men", "description": ""}
extra_int = extra_str  # Not OK. 'str' is not assignable to extra items type 'int'
extra_str = extra_int  # Not OK. 'int' is not assignable to extra items type 'str'
