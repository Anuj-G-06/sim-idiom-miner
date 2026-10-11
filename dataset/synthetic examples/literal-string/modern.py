"""PEP 675 - LiteralString: APIs that only accept literal (injection-safe) strings."""

from typing import LiteralString


def run_query(sql: LiteralString) -> str:
    # a checker rejects run_query(f"... {user_input}") at the call site
    return sql


assert run_query("SELECT name FROM users") == "SELECT name FROM users"
