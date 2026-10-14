Currency = Annotated[
    TypedDict("Currency", {"dollars": float, "pounds": float}, total=False),
    TaggedUnion,
]
