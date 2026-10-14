Ts = TypeVarTuple("Ts")
T = TypeVar("T", default=bool)


class Foo(Generic[Ts, T]): ...  # Type checker error


# Could be reasonably interpreted as either Ts = (int, str, float), T = bool
# or Ts = (int, str), T = float
Foo[int, str, float]
