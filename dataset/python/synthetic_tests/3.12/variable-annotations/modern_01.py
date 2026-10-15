"""PEP 526 - Syntax for Variable Annotations. Modern."""

from typing import get_type_hints

retries: int = 3
timeout_seconds: float = 1.5


class Server:
    host: str = "localhost"
    port: int = 8080


hints = get_type_hints(Server)
assert hints["port"] is int
assert retries == 3 and timeout_seconds == 1.5
