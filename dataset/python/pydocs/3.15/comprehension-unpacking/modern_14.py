# current:
return self.__class__(e for s in (self, other) for e in s)

# proposed:
return self.__class__(*s for s in (self, other))
