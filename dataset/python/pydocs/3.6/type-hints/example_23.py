import typing

if typing.TYPE_CHECKING:
    import expensive_mod


def a_func(arg: "expensive_mod.SomeClass") -> None:
    a_var = arg  # type: expensive_mod.SomeClass
    ...
