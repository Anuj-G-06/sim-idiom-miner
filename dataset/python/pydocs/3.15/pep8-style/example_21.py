# Wrong:
def foo():
    try:
        1 / 0
    finally:
        return 42
