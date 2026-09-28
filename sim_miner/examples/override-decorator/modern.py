"""PEP 698 - @override: renaming the base method becomes a checker error, not a silent detach."""

from typing import override


class Base:
    def ping(self) -> str:
        return "base"


class Sub(Base):
    @override
    def ping(self) -> str:
        return "sub"


assert Sub().ping() == "sub"
assert getattr(Sub.ping, "__override__", False) is True
