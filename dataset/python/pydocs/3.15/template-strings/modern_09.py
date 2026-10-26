value = 42
template = t"Value: {value:.2f}"
assert template.interpolations[0].format_spec == ".2f"
