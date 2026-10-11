"""PEP 749 - legacy workaround: __future__ import stringifies every annotation."""

from __future__ import annotations

from typing import get_type_hints


def build() -> Config:
    return Config()


class Config:
    pass


assert get_type_hints(build)["return"] is Config
assert isinstance(build(), Config)
