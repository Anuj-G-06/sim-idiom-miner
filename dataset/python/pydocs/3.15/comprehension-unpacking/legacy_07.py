def generator():
    for i in (0, 2, 4):
        for j in (y := [i, i+1]):
            yield j
