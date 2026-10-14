# current:
inherited_slots = set(
    itertools.chain.from_iterable(map(_get_slots, cls.__mro__[1:-1]))
)

# proposed:
inherited_slots = {*_get_slots(c) for c in cls.__mro__[1:-1]}
