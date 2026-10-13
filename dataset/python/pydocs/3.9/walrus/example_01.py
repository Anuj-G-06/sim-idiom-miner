f'{(x:=10)}'  # Valid, uses assignment expression
x = 10
f'{x:=10}'    # Valid, passes '=10' to formatter
