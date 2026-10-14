from typing import NotRequired, ReadOnly, TypedDict


class Movie(TypedDict):
    name: ReadOnly[str]
    year: ReadOnly[NotRequired[int | None]]


def movie_string(movie: Movie) -> str:
    if movie.get("year") is None:
        return movie["name"]
    else:
        return f'{movie["name"]} ({movie["year"]})'


class HasTimestamp(TypedDict):
    timestamp: float


class HasTimestampedMetadata(TypedDict):
    metadata: ReadOnly[HasTimestamp]


def update_metadata_timestamp(d: HasTimestampedMetadata) -> None:
    d["metadata"]["timestamp"] = now()


class Logs(HasTimestamp):
    loglines: list[str]


class UserAudit(TypedDict):
    name: str
    metadata: Logs


def rename_user(d: UserAudit, name: str) -> None:
    d["name"] = name
    update_metadata_timestamp(d)  # Now OK
