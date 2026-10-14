from __future__ import annotations


class ImSet:
    def add(self, a: ImSet) -> List[ImSet]: ...


assert ImSet.add.__annotations__ == {"a": "ImSet", "return": "List[ImSet]"}
