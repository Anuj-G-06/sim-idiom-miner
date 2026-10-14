from typing import reveal_type
from typing import Generic
from typing import Unpack
from typing import TypeVarTuple

DefaultTs = TypeVarTuple("DefaultTs", default=Unpack[tuple[str, int]])


class Foo(Generic[*DefaultTs]): ...


reveal_type(Foo)  # type is type[Foo[DefaultTs = *tuple[str, int]]]
reveal_type(Foo())  # type is Foo[str, int]
reveal_type(Foo[int, bool]())  # type is Foo[int, bool]
