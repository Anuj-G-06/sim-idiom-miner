Ts = TypeVarTuple('Ts')
def foo(*args: *Ts): pass
foo.__annotations__
