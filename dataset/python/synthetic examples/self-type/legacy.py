"""PEP 673 - legacy: a bound TypeVar to type 'self', declared far from its use."""

from typing import TypeVar

TQuery = TypeVar("TQuery", bound="Query")


class Query:
    def __init__(self) -> None:
        self.terms: list[str] = []

    def where(self: TQuery, term: str) -> TQuery:
        self.terms.append(term)
        return self


class SqlQuery(Query):
    pass


q = SqlQuery().where("a").where("b")
assert isinstance(q, SqlQuery)
assert q.terms == ["a", "b"]
