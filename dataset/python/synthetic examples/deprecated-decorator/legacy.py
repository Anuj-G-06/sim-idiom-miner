"""PEP 702 - legacy: hand-raised DeprecationWarning, invisible to type checkers."""

import warnings


def old_api() -> int:
    warnings.warn("Use new_api() instead", DeprecationWarning, stacklevel=2)
    return 1


with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    assert old_api() == 1

assert caught and issubclass(caught[0].category, DeprecationWarning)
