from typing import TypeVar, Generic

T = TypeVar("T")


class MyClass(Generic[T]):
    def meth_1(self, x: T) -> T: ...  # T here
    def meth_2(self, x: T) -> T: ...  # and here are always the same


a = MyClass()  # type: MyClass[int]
a.meth_1(1)  # OK
a.meth_2("a")  # This is an error!
