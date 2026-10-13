@property
def values(self) -> tuple[object, ...]:
    return tuple(i.value for i in self.interpolations)
