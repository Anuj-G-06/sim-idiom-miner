class Container(Generic[T]):
    def __init__(self, value: T) -> None:
        self.value = value


literal_string: LiteralString = "hello"
x: Container[LiteralString] = Container(literal_string)  # OK

s: str
x_error: Container[LiteralString] = Container(s)  # Not OK
