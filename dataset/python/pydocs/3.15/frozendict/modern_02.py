a = frozendict(x=1, y=2)
b = frozendict(y=2, x=1)
hash(a) == hash(b)
a == b
