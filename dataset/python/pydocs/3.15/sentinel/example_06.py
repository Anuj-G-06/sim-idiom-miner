MISSING = sentinel('MISSING')

def foo(value: int | MISSING = MISSING) -> int:
    ...
