from typing import TypeIs


# Correct
def good_typeis(x: object) -> TypeIs[int]:
    return isinstance(x, int)


# Incorrect: does not return True for all ints
def bad_typeis1(x: object) -> TypeIs[int]:
    return isinstance(x, int) and x > 0


# Incorrect: returns True for some non-ints
def bad_typeis2(x: object) -> TypeIs[int]:
    return isinstance(x, (int, float))
