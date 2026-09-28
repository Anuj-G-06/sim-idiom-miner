"""PEP 544 - Protocols: structural subtyping. Modern."""

from typing import Protocol, runtime_checkable


@runtime_checkable
class Closable(Protocol):
    def close(self) -> None: ...


class File:  # no inheritance needed - conformance is structural
    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True


f = File()
assert isinstance(f, Closable)
f.close()
assert f.closed
