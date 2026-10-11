"""PEP 591 - Final qualifier: constants and unsubclassable classes."""

from typing import Final, final

MAX_SIZE: Final = 9000
MAX_TIMEOUT: Final[int] = 60


@final
class Settings:
    debug: Final[bool] = False


assert MAX_SIZE == 9000 and MAX_TIMEOUT == 60
assert Settings.debug is False
