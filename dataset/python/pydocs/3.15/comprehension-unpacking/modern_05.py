# current:
ignored_names = []
for pattern in patterns:
    ignored_names.extend(fnmatch.filter(names, pattern))
return set(ignored_names)

# proposed:
return {*fnmatch.filter(names, pattern) for pattern in patterns}
