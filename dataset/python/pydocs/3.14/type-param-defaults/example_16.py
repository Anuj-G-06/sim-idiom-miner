Ts = TypeVarTuple("Ts")
P = ParamSpec("P", default=[float, bool])


class Foo(Generic[Ts, P]): ...  # Valid


Foo[int, str]  # Ts = (int, str), P = [float, bool]
Foo[int, str, [bytes]]  # Ts = (int, str), P = [bytes]
