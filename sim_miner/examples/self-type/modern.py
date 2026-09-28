"""PEP 673 - Self: fluent interfaces that survive subclassing."""

from typing import Self


class Query:
    def __init__(self) -> None:
        self.terms: list[str] = []

    def where(self, term: str) -> Self:
        self.terms.append(term)
        return self


class SqlQuery(Query):
    pass


q = SqlQuery().where("a").where("b")   # stays SqlQuery through the chain
assert isinstance(q, SqlQuery)
assert q.terms == ["a", "b"]
