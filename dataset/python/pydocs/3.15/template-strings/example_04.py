name = "World"
template = t"Hello {name}"
assert template.interpolations[0].expression == "name"
