name = "World"
template = t"Hello {name}"
assert template.interpolations[0].value == "World"
