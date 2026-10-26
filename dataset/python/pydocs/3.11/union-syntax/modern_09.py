class M(type):
    def __or__(self, other): return "Hello"

class C(metaclass=M): pass

C | int
int | C
Union[C, int]
