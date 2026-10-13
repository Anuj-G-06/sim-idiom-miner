def foo(s: str) -> None:
    if s == "bar":
        reveal_type(s)  # => Literal["bar"]
