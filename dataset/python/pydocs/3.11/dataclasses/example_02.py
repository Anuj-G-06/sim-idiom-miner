from dataclasses import dataclass


@dataclass
class C: ...


@dataclass()
class C: ...


@dataclass(init=True, repr=True, eq=True, order=False, unsafe_hash=False, frozen=False)
class C: ...
