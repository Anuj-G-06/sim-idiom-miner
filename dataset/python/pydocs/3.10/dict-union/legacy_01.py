d1 = {'spam': 1}
d2 = {'eggs': 2}
merged = ChainMap(d2, d1)
merged['eggs'] = 999
d2
