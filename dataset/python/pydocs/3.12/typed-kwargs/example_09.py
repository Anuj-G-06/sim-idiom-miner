from typing import Unpack
from typing import TypedDict


class Vehicle: ...


class Car(Vehicle): ...


class Motorcycle(Vehicle): ...


class Vehicles(TypedDict):
    car: Car
    moto: Motorcycle


def dest(**kwargs: Unpack[Vehicles]): ...
def src(**kwargs: Vehicle): ...


dest = src  # OK!
