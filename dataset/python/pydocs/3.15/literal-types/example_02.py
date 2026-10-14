def expects_str(x: str) -> None: ...


var: Literal["foo"] = "foo"

# Legal: Literal["foo"] is a subtype of str
expects_str(var)
