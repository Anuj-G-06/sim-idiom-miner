d = frozendict(x=1)
copy = d
d |= frozendict(y=2)
d
copy   # left unchanged
