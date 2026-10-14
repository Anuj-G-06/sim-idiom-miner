from typing import Union


class bytes:
    ...

    def __getitem__(self, a: Union[int, slice]) -> Union[int, bytes]: ...
