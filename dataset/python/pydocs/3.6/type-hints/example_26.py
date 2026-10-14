def quux(__x: int) -> None: ...


quux(3)  # This call is fine.

quux(__x=3)  # This call is an error.
