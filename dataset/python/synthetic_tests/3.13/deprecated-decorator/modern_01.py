"""PEP 702 - @warnings.deprecated: visible to type checkers AND warns at runtime."""

import warnings
from warnings import deprecated


@deprecated("Use new_api() instead")
def old_api() -> int:
    return 1


with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    assert old_api() == 1

assert caught and issubclass(caught[0].category, DeprecationWarning)
