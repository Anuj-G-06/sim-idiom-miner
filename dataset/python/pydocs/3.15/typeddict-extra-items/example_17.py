from typing import TypedDict


class MovieExtraStr(TypedDict, extra_items=str):
    name: str


extra_str: MovieExtraStr = {"name": "Blade Runner", "summary": ""}
str_mapping: Mapping[str, str] = extra_str  # OK


class MovieExtraInt(TypedDict, extra_items=int):
    name: str


extra_int: MovieExtraInt = {"name": "Blade Runner", "year": 1982}
int_mapping: Mapping[str, int] = (
    extra_int  # Not OK. 'int | str' is not assignable with 'int'
)
int_str_mapping: Mapping[str, int | str] = extra_int  # OK
