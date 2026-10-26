# current:
return itertools.chain.from_iterable(
    path.search(prepared) for path in map(FastPath, paths)
)

# proposed:
return (*FastPath(path).search(prepared) for path in paths)
