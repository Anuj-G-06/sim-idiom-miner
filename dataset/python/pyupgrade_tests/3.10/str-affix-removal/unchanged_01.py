if x.startswith(S):
    x = x[len(S):]
elif x.endswith(T):
    x = x[:-1 * len(T)]
