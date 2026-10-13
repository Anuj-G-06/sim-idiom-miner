def g():
    raise RuntimeError("boom")

def f():
    return [g() for x in [1]]
