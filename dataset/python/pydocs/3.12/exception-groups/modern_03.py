eg = MyExceptionGroup("eg", [TypeError(1), ValueError(2)], 42)

match, rest = eg.split(ValueError)
print(f'match: {match!r}: {match.errcode}')
print(f'rest: {rest!r}: {rest.errcode}')
