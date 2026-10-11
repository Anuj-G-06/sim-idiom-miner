"""PEP 526 - legacy: type comments instead of annotations."""

retries = 3  # type: int
timeout_seconds = 1.5  # type: float


class Server(object):
    host = "localhost"  # type: str
    port = 8080  # type: int


assert Server.port == 8080
assert retries == 3 and timeout_seconds == 1.5
