# current:
search_locations = set(chain.from_iterable(
    getattr(spec, 'submodule_search_locations', [])
    for spec in specs if spec
))

# proposed:
search_locations = {
    *getattr(spec, 'submodule_search_locations', [])
    for spec in specs if spec
}
