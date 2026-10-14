class User: ...  # Abstract base for User classes


class BasicUser(User): ...


class ProUser(User): ...


class TeamUser(User): ...


def new_user(user_class):
    user = user_class()
    # (Here we could write the user object to a database)
    return user


def new_user(user_class: type) -> User: ...
