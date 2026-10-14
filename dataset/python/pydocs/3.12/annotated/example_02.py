from typing import Annotated, TypedDict

Currency = Annotated[
    TypedDict("Currency", {"dollars": float, "pounds": float}, total=False),
    TaggedUnion,
]
