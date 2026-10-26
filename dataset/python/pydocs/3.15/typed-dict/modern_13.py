class A(TypedDict, total=False):
    x: int
    y: int

class B(TypedDict, total=False):
    x: int

class C(TypedDict, total=False):
    x: int
    y: str

def f(a: A) -> None:
    a['y'] = 1

def g(b: B) -> None:
    f(b)  # Type check error: 'B' incompatible with 'A'

c: C = {'x': 0, 'y': 'foo'}
g(c)
c['y'] + 'bar'  # Runtime error: int + str
