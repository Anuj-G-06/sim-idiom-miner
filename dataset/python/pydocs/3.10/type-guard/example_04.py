from typing import Type
from typing import Any
from typing import Set
from typing import TypeVar
from typing import TypeGuard
from typing import List


def is_str_list(val: List[object], allow_empty: bool) -> TypeGuard[List[str]]:
    if len(val) == 0:
        return allow_empty
    return all(isinstance(x, str) for x in val)


_T = TypeVar("_T")


def is_set_of(val: Set[Any], type: Type[_T]) -> TypeGuard[Set[_T]]:
    return all(isinstance(x, type) for x in val)
