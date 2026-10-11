"""PEP 589 - legacy: heterogeneous dict typed as dict[str, Any]; keys unchecked."""

from typing import Any

movie: dict[str, Any] = {"title": "Blade Runner", "year": 1982}
assert movie["year"] == 1982
