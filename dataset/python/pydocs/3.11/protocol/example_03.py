from abc import ABC

class MyTuple(ABC):
    pass

MyTuple.register(tuple)

assert issubclass(tuple, MyTuple)
assert isinstance((), MyTuple)
