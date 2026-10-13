def f():
    if False: a = 0
    print(a)  # raises UnboundLocalError
