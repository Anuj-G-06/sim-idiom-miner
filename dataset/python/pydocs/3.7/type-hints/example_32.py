def quux(__x: int, __y__: int = 0) -> None: ...


quux(3, __y__=1)  # This call is fine.

quux(__x=3)  # This call is an error.
