class Example(TypedDict):
    animal: Animal
    string: str
    number: NotRequired[int]


def src(**kwargs: Unpack[Example]): ...
def dest(*, animal: Dog, string: str, number: int = ...): ...


dest = src  # OK!
