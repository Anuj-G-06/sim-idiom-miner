async def spam(ignored: int) -> str:
    return "spam"


async def foo() -> None:
    bar = await spam(42)  # type: str
