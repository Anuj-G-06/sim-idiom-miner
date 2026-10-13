def gen():
    i = 0
    while i < 100000000:
        yield i
        i += 1

list(gen())
