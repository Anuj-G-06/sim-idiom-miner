while total != (total := total + term):
    term *= mx2 / (i*(i+1))
    i += 2
return total
