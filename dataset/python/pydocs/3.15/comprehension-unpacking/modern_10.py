# current:
parents = itertools.chain.from_iterable(map(_parents, names))

# proposed:
parents = (*_parents(name) for name in names)
