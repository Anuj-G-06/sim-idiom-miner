class Dog(TypedDict):
    name: str
    owner: 'NotRequired[str|None]'
