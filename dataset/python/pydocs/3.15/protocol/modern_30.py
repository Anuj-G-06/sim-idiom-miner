T = TypeVar('T')

class P(Protocol[T]):  # Protocol is declared as invariant.
    def meth(self) -> T:
        ...
class C:
    def meth(self) -> float:
        ...
class D(C):
    def meth(self) -> int:
        ...
