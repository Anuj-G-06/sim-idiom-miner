var = ContextVar('var')

ctx = copy_context()
ctx[var] = 'value'
print(ctx[var])  # Prints 'value'

print(var.get())  # Raises a LookupError
