def py2c(source):
    prefix = source.removesuffix(".py")
    return f"{prefix}.c"
