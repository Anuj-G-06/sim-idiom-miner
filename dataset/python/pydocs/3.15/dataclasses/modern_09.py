@dataclass
class D:
    x: list = field(default_factory=list)

assert D().x is not D().x
