x1 = TypeForm(str | None)
reveal_type(x1)  # Revealed type is "TypeForm[str | None]"

x2 = TypeForm('list[int]')
reveal_type(x2)  # Revealed type is "TypeForm[list[int]]"

x3 = TypeForm('type(1)')  # Error: invalid type expression
