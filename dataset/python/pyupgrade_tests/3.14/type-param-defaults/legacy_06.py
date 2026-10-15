from collections.abc import AsyncGenerator
async def f() -> AsyncGenerator[int, None]: yield 1
