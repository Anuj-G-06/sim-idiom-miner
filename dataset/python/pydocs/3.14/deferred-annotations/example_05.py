mytype = str


def foo(a: mytype):
    pass


mytype = int
print(foo.__annotations__["a"])
