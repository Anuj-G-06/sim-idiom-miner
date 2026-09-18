"""PEP 560 - core support for generic types: __class_getitem__ without metaclasses."""


class Matrix:
    def __class_getitem__(cls, item: type) -> str:
        return f"{cls.__name__}[{item.__name__}]"


assert Matrix[int] == "Matrix[int]"
