results = [(x, y, x/y) for x in input_data if (y := f(x)) > 0]
