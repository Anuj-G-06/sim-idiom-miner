from typing import Mapping
from typing import Any
from typing import List
from dataclasses import dataclass


@dataclass(init=False)
class ArgHolder:
    args: List[Any]
    kwargs: Mapping[Any, Any]

    def __init__(self, *args, **kwargs):
        self.args = args
        self.kwargs = kwargs


a = ArgHolder(1, 2, three=3)
