"""PEP 8 - Style Guide for Python Code. Modern: conformant naming and layout."""

MAX_RETRIES = 3


def fetch_user_name(user_id: int) -> str:
    """Return a display name for the given user id."""
    if user_id < 0:
        raise ValueError("user_id must be non-negative")
    return f"user-{user_id}"


assert fetch_user_name(7) == "user-7"
