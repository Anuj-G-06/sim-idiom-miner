from typing import reveal_type
from typing import Generic
from typing import ParamSpec

DefaultP = ParamSpec("DefaultP", default=[str, int])


class Foo(Generic[DefaultP]): ...


reveal_type(Foo)  # type is type[Foo[DefaultP = [str, int]]]
reveal_type(Foo())  # type is Foo[[str, int]]
reveal_type(Foo[[bool, bool]]())  # type is Foo[[bool, bool]]
