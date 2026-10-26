ctx = copy_context()

def func():
    ctx[var] = 'value'

    # Contrary to the previous example, this would work
    # because 'func()' is running within 'ctx'.
    print(ctx[var])
    print(var.get())

ctx.run(func)
