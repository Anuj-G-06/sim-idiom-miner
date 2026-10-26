while a > (d := x // a**(n-1)):
    a = ((n-1)*a + d) // n
return a
