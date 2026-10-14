from typing import TypeVar, Generic

T = TypeVar('T')

class Node(Generic[T]):
    ...

from typing import TypeVar, Generic

T = TypeVar('T')

class Node(Generic[T]):
    def __init__(self, label: T = None) -> None:
        ...

x = Node('')  # Inferred type is Node[str]
y = Node(0)   # Inferred type is Node[int]
z = Node()    # Inferred type is Node[Any]

# (continued from previous example)
a = Node()  # type: Node[int]
b = Node()  # type: Node[str]

# (continued from previous example)
IntNode = Node[int]
StrNode = Node[str]
p = IntNode()    # Inferred type is Node[str]
q = StrNode()    # Inferred type is Node[int]
r = IntNode('')  # Error
s = StrNode(0)   # Error
