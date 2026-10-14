import sys


def my_filter(importer, name, fromlist):
    # Don't lazily import modules known to have side effects
    if name in {"problematic_module", "another_module"}:
        return False  # Import eagerly
    return True  # Allow lazy import


sys.set_lazy_imports_filter(my_filter)
