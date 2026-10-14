from dataclasses import replace
from dataclasses import field
from dataclasses import dataclass


@dataclass
class Square:
    length: float
    area: float = field(init=False, default=0.0)

    def __post_init__(self):
        self.area = self.length * self.length


s1 = Square(1.0)
s2 = replace(s1, length=2.0)
