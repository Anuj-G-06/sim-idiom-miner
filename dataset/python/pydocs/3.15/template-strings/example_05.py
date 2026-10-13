name = "World"
template = t"Hello {name!r}"
assert template.interpolations[0].conversion == "r"
