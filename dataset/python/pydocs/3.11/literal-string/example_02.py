from typing import TypeVar
from typing import List
from typing import LiteralString

variable_annotation: LiteralString


def my_function(literal_string: LiteralString) -> LiteralString: ...


class Foo:
    my_attribute: LiteralString


type_argument: List[LiteralString]

T = TypeVar("T", bound=LiteralString)
