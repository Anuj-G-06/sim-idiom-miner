from dataclasses import dataclass


@dataclass
class C:
    a: int  # 'a' has no default value
    b: int = 0  # assign a default value for 'b'
