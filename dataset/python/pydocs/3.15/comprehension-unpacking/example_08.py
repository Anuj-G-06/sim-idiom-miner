# current:
exceptions = [exc for sub in exceptions for exc in sub]

# proposed:
exceptions = [*sub for sub in exceptions]
