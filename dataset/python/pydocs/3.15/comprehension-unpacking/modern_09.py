# current:
return _chain.from_iterable(_starmap(_repeat, self.items()))

# proposed:
return (*_repeat(elt, num) for elt, num in self.items())
