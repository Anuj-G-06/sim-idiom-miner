def get_type() -> type[int]: ...


t3: TypeForm[int | str] = get_type()  # OK
t4: TypeForm[str] = get_type()  # Error
