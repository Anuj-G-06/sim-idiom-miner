from typing import TypeIs, Literal

type Direction = Literal["N", "E", "S", "W"]


def is_direction(x: str) -> TypeIs[Direction]:
    return x in {"N", "E", "S", "W"}


def maybe_direction(x: str) -> None:
    if is_direction(x):
        print(f"{x} is a cardinal direction")
    else:
        print(f"{x} is not a cardinal direction")
