def foo(*args: str, **kwds: int): ...


foo("a", "b", "c")
foo(x=1, y=2)
foo("", z=0)
