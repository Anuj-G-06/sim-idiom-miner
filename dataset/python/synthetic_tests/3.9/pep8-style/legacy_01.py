"""PEP 8 - legacy: camelCase names, cramped operators, one-line bodies."""

maxRetries = 3


def FetchUserName(userId):
    if userId < 0:
        raise ValueError("bad id")
    return "user-" + str(userId)


assert FetchUserName(7) == "user-7"
