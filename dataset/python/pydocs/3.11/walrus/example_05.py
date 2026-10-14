def g():
    TARGET = ...

    def f():
        nonlocal TARGET
        a = [TARGET := EXPR for VAR in ITERABLE]
