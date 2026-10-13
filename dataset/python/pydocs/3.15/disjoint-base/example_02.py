class A: pass
class B: pass

def f(x: A):
    if isinstance(x, B):
        print("It's both!")
