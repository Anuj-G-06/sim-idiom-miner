from typing import NotRequired
from typing import Unpack
from typing import TypedDict


class Animal(TypedDict):
    name: str


class Dog(Animal):
    breed: str


def accept_animal(**kwargs: Unpack[Animal]): ...
def accept_dog(**kwargs: Unpack[Dog]): ...


accept_dog = accept_animal  # OK! Expression of type Dog can be
# assigned to a variable of type Animal.

accept_animal = accept_dog  # WRONG! Expression of type Animal
# cannot be assigned to a variable of type Dog.

from typing import TypedDict


class Example(TypedDict):
    animal: Animal
    string: str
    number: NotRequired[int]


def src(**kwargs: Unpack[Example]): ...
def dest(*, animal: Dog, string: str, number: int = ...): ...


dest = src  # OK!
