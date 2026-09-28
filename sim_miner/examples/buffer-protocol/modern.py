"""PEP 688 - the buffer protocol as a typeable, runtime-checkable ABC."""

from collections.abc import Buffer


def head(data: Buffer, n: int = 4) -> bytes:
    return bytes(memoryview(data)[:n])


assert head(b"abcdef") == b"abcd"
assert head(bytearray(b"xyz"), 2) == b"xy"
assert isinstance(memoryview(b"m"), Buffer)
