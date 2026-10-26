def f(v):
    try:
        raise ValueError(v)
    except ValueError as e:
        return e

try:
    raise ExceptionGroup("one", [f(1)])
except ExceptionGroup as e:
    eg = e

raise ExceptionGroup("two", [f(2), eg])
