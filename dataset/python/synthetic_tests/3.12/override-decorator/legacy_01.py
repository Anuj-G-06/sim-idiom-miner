"""PEP 698 - legacy: overriding silently; if Base.ping is renamed this detaches unnoticed."""


class Base:
    def ping(self) -> str:
        return "base"


class Sub(Base):
    def ping(self) -> str:
        return "sub"


assert Sub().ping() == "sub"
