from typing import NotRequired
from typing import TypedDict


class IntDict(TypedDict, extra_items=int):
    pass


class IntDictWithNum(IntDict):
    num: NotRequired[int]


def f(x: IntDict) -> None:
    v: dict[str, int] = x  # OK
    v.clear()  # OK


not_required_num_dict: IntDictWithNum = {"num": 1, "bar": 2}
regular_dict: dict[str, int] = not_required_num_dict  # OK
f(not_required_num_dict)  # OK
