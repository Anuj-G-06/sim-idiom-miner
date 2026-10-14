from typing import TypedDict


class Parent(TypedDict, extra_items=int | None):
    pass


class Child(
    Parent, extra_items=int
):  # Not OK. Like any other TypedDict item, extra_items's type cannot be changed
    pass
