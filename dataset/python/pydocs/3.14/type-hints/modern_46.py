T = TypeVar('T', bound='C')
class C:
    @classmethod
    def factory(cls: Type[T]) -> T:
        ...
        # make a new instance of cls

class D(C): ...
d = D.factory()  # type here should be D
