"""PEP 749/649 - deferred annotations: forward references work with no workarounds."""

import annotationlib


def build() -> Config:      # Config is defined AFTER build - no quotes, no __future__
    return Config()


class Config:
    pass


anns = annotationlib.get_annotations(build, format=annotationlib.Format.VALUE)
assert anns["return"] is Config
assert isinstance(build(), Config)
