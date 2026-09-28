from typing import Annotated, get_type_hints
def func(x: Annotated[int, "metadata"]) -> None: pass

get_type_hints(func)
get_type_hints(func, include_extras=True)
