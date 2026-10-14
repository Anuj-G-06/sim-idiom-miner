from dataclasses import asdict
from typing import List
from dataclasses import dataclass


@dataclass
class Point:
    x: int
    y: int


@dataclass
class C:
    l: List[Point]


p = Point(10, 20)
assert asdict(p) == {"x": 10, "y": 20}

c = C([Point(0, 0), Point(10, 4)])
assert asdict(c) == {"l": [{"x": 0, "y": 0}, {"x": 10, "y": 4}]}

from dataclasses import astuple

assert astuple(p) == (10, 20)
assert astuple(c) == ([(0, 0), (10, 4)],)
