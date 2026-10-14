def yield_from(iterables):
    for iterable in iterables:
        yield from iterable


def explicit_loop(iterables):
    for iterable in iterables:
        for item in iterable:
            yield item


# Both produce the same sequence of values
x = list(yield_from([[1, 2], [3, 4]]))
y = list(explicit_loop([[1, 2], [3, 4]]))
print(x == y)  # prints True

g = (*(y := [i, i + 1]) for i in (0, 2, 4))
y
next(g)
y
next(g)
y
next(g)
y
