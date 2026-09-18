"""PEP 544 - legacy: nominal interfaces via abc.ABC; conformance requires inheritance."""

from abc import ABC, abstractmethod


class Closable(ABC):
    @abstractmethod
    def close(self) -> None: ...


class File(Closable):  # must inherit, or isinstance() says no
    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True


f = File()
assert isinstance(f, Closable)
f.close()
assert f.closed
