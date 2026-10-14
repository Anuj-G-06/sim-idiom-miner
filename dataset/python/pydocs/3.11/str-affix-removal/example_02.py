s = "Foo" * 100 + "Bar"
prefix = "Foo"
while s.startswith(prefix):
    s = s.removeprefix(prefix)
s
