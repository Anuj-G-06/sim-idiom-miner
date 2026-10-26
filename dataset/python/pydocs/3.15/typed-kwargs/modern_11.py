def bar(**kwargs: Unpack[Animal]):
    name = kwargs["name"]
    takes_name(name)
