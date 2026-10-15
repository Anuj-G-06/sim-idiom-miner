from __future__ import annotations
from collections.abc import AsyncGenerator
async def f() -> AsyncGenerator[int, None]: yield 1
