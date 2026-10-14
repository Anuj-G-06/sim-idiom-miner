from typing import TypeVar


class Employee: ...


class Manager(Employee): ...


E = TypeVar("E", bound=Employee)


def dump_employee(e: E) -> None: ...


dump_employee(Manager())  # OK
