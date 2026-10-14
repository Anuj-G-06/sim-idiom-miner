X = int


class Foo[T: X, U: X]:
    t, u = T, U


print(Foo.t.__bound__)  # prints "int"
X = str
print(Foo.u.__bound__)  # prints "str"
