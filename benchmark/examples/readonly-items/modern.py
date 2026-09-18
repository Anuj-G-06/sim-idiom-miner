"""PEP 705 - ReadOnly TypedDict items: checkers reject writes to frozen keys."""

from typing import ReadOnly, TypedDict


class Account(TypedDict):
    id: ReadOnly[int]      # a checker rejects acct["id"] = ...
    balance: float


acct: Account = {"id": 1, "balance": 10.0}
acct["balance"] += 5
assert acct == {"id": 1, "balance": 15.0}
assert "id" in Account.__readonly_keys__
