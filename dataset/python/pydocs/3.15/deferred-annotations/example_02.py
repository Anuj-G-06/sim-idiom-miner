def foo(x: int = 3, y: MyType = None) -> float: ...
class MyType: ...


foo_y_annotation = foo.__annotations__["y"]

annotations = {"x": int, "y": MyType, "return": float}


def foo(x=3, y="abc"): ...


foo.__annotations__ = annotations


class MyType: ...


foo_y_annotation = foo.__annotations__["y"]
