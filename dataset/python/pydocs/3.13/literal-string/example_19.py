from typing import LiteralString
from typing import overload


# before
def capitalize(self) -> str: ...


# after
@overload
def capitalize(self: LiteralString) -> LiteralString: ...
@overload
def capitalize(self) -> str: ...
