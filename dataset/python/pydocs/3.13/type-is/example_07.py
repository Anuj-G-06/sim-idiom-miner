from typing import TypeGuard, TypeIs, reveal_type, final


class Base: ...


class Child(Base): ...


@final
class Unrelated: ...


def is_base_typeguard(x: object) -> TypeGuard[Base]:
    return isinstance(x, Base)


def is_base_typeis(x: object) -> TypeIs[Base]:
    return isinstance(x, Base)


def use_typeguard(x: Child | Unrelated) -> None:
    if is_base_typeguard(x):
        reveal_type(x)  # Base
    else:
        reveal_type(x)  # Child | Unrelated


def use_typeis(x: Child | Unrelated) -> None:
    if is_base_typeis(x):
        reveal_type(x)  # Child
    else:
        reveal_type(x)  # Unrelated
