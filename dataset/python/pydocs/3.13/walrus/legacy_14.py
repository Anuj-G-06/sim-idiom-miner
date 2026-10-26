diff = x - x_base
if diff:
    g = gcd(diff, n)
    if g > 1:
        return g
