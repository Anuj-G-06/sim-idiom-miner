T = TypeVar('T', bound='Copyable')
class Copyable:
    def copy(self: T) -> T:
        ...
        # return a copy of self

class C(Copyable): ...
c = C()
c2 = c.copy()  # type here should be C
