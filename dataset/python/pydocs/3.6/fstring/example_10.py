def fn(l, incr):
    result = l[0]
    l[0] += incr
    return result


lst = [0]
f"{fn(lst,2)} {fn(lst,3)}"
f"{fn(lst,2)} {fn(lst,3)}"
lst
