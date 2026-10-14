from typing import LiteralString


def return_literal_string() -> LiteralString:
    return "foo" if condition1() else "bar"  # OK


def return_literal_str2(literal_string: LiteralString) -> LiteralString:
    return "foo" if condition1() else literal_string  # OK


def return_literal_str3() -> LiteralString:
    if condition1():
        result: Literal["foo"] = "foo"
    else:
        result: LiteralString = "bar"

    return result  # OK
