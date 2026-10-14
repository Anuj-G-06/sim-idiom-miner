from typing import LiteralString


def add_limit(query: LiteralString) -> LiteralString:
    return query + " LIMIT = 1"


def my_query(query: LiteralString, user_id: str) -> None:
    sql_connection().execute(add_limit(query), (user_id,))  # OK
