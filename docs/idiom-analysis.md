# Idiom analysis — from the official PEPs

**Generated from [`scripts/analyze_idioms.py`](../scripts/analyze_idioms.py), which reads
`peps.python.org/pep-NNNN/` directly.** Abstracts are quoted, not summarised. Where the PEP
does not state something, this says so rather than guessing.

This is step 1 of stage 3: understand each idiom from the authoritative source before
writing a detector for it.

## Summary

| PEP | title | status | ver | topic | `__future__` | typing_extensions | deprecates | wave |
|---|---|---|---|---|---|---|---|---|
| [8](https://peps.python.org/pep-0008/) | Style Guide for Python Code | Active | — | — | `barry_as_FLUFL` | — | — | — |
| [544](https://peps.python.org/pep-0544/) | Protocols: Structural subtyping (static  | Final | 3.8 | Typing | — | yes | — | — |
| [560](https://peps.python.org/pep-0560/) | Core support for typing module and gener | Final | 3.7 | Typing | — | — | — | — |
| [561](https://peps.python.org/pep-0561/) | Distributing and Packaging Type Informat | Final | 3.7 | Packaging , Typing | — | — | — | — |
| [589](https://peps.python.org/pep-0589/) | TypedDict: Type Hints for Dictionaries w | Final | 3.8 | Typing | — | yes | — | — |
| [591](https://peps.python.org/pep-0591/) | Adding a final qualifier to typing | Final | 3.8 | Typing | — | yes | — | — |
| [593](https://peps.python.org/pep-0593/) | Flexible function and variable annotatio | Final | 3.9 | Typing | — | — | — | — |
| [612](https://peps.python.org/pep-0612/) | Parameter Specification Variables | Final | 3.10 | Typing | — | — | — | — |
| [613](https://peps.python.org/pep-0613/) | Explicit Type Aliases | Final | 3.10 | Typing | — | — | — | — |
| [646](https://peps.python.org/pep-0646/) | Variadic Generics | Final | 3.11 | Typing | — | — | — | — |
| [647](https://peps.python.org/pep-0647/) | User-Defined Type Guards | Final | 3.10 | Typing | — | — | — | — |
| [655](https://peps.python.org/pep-0655/) | Marking individual TypedDict items as re | Final | 3.11 | Typing | `annotations` | yes | yes | — |
| [675](https://peps.python.org/pep-0675/) | Arbitrary Literal String Type | Final | 3.11 | Typing | — | yes | — | — |
| [681](https://peps.python.org/pep-0681/) | Data Class Transforms | Final | 3.11 | Typing | — | — | — | — |
| [688](https://peps.python.org/pep-0688/) | Making the buffer protocol accessible in | Final | 3.12 | Typing | — | yes | yes | — |
| [692](https://peps.python.org/pep-0692/) | Using TypedDict for more precise **kwarg | Final | 3.12 | Typing | — | — | — | — |
| [696](https://peps.python.org/pep-0696/) | Type Defaults for Type Parameters | Final | 3.13 | Typing | — | — | — | — |
| [698](https://peps.python.org/pep-0698/) | Override Decorator for Static Typing | Final | 3.12 | Typing | — | — | — | — |
| [702](https://peps.python.org/pep-0702/) | Marking deprecations using the type syst | Final | 3.13 | Typing | — | yes | yes | — |
| [705](https://peps.python.org/pep-0705/) | TypedDict: Read-only items | Final | 3.13 | Typing | — | — | — | — |
| [742](https://peps.python.org/pep-0742/) | Narrowing types with TypeIs | Final | 3.13 | Typing | — | yes | yes | — |
| [749](https://peps.python.org/pep-0749/) | Implementing PEP 649 | Final | 3.14 | Typing | `annotations` | yes | yes | — |
| [484](https://peps.python.org/pep-0484/) | Type Hints | Final | 3.5 | Typing | `annotations` | — | yes | **1** |
| [526](https://peps.python.org/pep-0526/) | Syntax for Variable Annotations | Final | 3.6 | Typing | — | — | — | **1** |
| [604](https://peps.python.org/pep-0604/) | Allow writing union types as X \| Y | Final | 3.10 | Typing | `annotations` | — | — | **1** |
| [673](https://peps.python.org/pep-0673/) | Self Type | Final | 3.11 | Typing | — | — | — | **1** |
| [695](https://peps.python.org/pep-0695/) | Type Parameter Syntax | Final | 3.12 | Typing | — | — | yes | **1** |
| [563](https://peps.python.org/pep-0563/) | Postponed Evaluation of Annotations | Superseded | 3.7 | Typing | `annotations` | — | yes | proposed |
| [585](https://peps.python.org/pep-0585/) | Type Hinting Generics In Standard Collec | Final | 3.9 | Typing | `annotations` | — | yes | proposed |
| [586](https://peps.python.org/pep-0586/) | Literal Types | Final | 3.8 | Typing | `unicode_literals` | yes | — | proposed |
| [649](https://peps.python.org/pep-0649/) | Deferred Evaluation Of Annotations Using | Final | 3.14 | Typing | `annotations` | — | yes | proposed |
| [3107](https://peps.python.org/pep-3107/) | Function Annotations | Final | 3.0 | — | — | — | — | proposed |

---

# Wave 1 — the first five


## PEP 484 — Type Hints

| | |
|---|---|
| status | **Final** |
| Python version | 3.5, released 2015-09-13 |
| mining window | 2014-09-13 → 2016-09-13 |
| topic | Typing |
| created | 29-Sep-2014 |
| SIM detector | annotation-resolvability |
| rate computable | yes |
| `__future__` | `from __future__ import annotations` |
| `typing_extensions` | not mentioned |
| deprecation language | present |

**Abstract** (quoted from the PEP):

> PEP 3107 introduced syntax for function annotations, but the semantics were deliberately left undefined. There has now been enough 3rd party usage for static type analysis that the community would benefit from a standard vocabulary and baseline tools within the standard library. This PEP introduces a provisional module to provide these standard definitions and tools, along with some conventions for situations where annotations are not available. Note that this PEP still explicitly does NOT prevent other uses of annotations, nor does it require (or forbid) any particular processing of annotations, even when they conform to this specification. It simply enables better coordination, as PEP 333 did for web frameworks. For example, here is a simple function whose argument and return type are declared in the annotations: def greeting ( name : str ) -> str : return 'Hello ' + name While these annotations are available at runtime through the usual __annotations__ attribute, no type checking happens at runtime . Instead, the proposal assumes the existence of a separate off-line type checker which users can run over their source code voluntarily. Essentially, such a type checker acts as a very powerful linter. (While it would of course be possible for individual users to employ a similar checker at run time for Design By Contract enforcement or JIT optimization, those tools are not yet a

**From the PEP text:**

```python
def greeting ( name : str ) -> str : return 'Hello ' + name
```
```python
def greeting ( name : str ) -> str : return 'Hello ' + name
```


## PEP 526 — Syntax for Variable Annotations

| | |
|---|---|
| status | **Final** |
| Python version | 3.6, released 2016-12-23 |
| mining window | 2015-12-23 → 2017-12-23 |
| topic | Typing |
| created | 09-Aug-2016 |
| SIM detector | variable-annotations |
| rate computable | no |
| `__future__` | not mentioned in the PEP |
| `typing_extensions` | not mentioned |
| deprecation language | absent |

**Abstract** (quoted from the PEP):

> PEP 484 introduced type hints, a.k.a. type annotations. While its main focus was function annotations, it also introduced the notion of type comments to annotate variables: # 'primes' is a list of integers primes = [] # type: List[int] # 'captain' is a string (Note: initial value is a problem) captain = ... # type: str class Starship : # 'stats' is a class variable stats = {} # type: Dict[str, int] This PEP aims at adding syntax to Python for annotating the types of variables (including class variables and instance variables), instead of expressing them through comments: primes : List [ int ] = [] captain : str # Note: no initial value! class Starship : stats : ClassVar [ Dict [ str , int ]] = {} PEP 484 explicitly states that type comments are intended to help with type inference in complex cases, and this PEP does not change this intention. However, since in practice type comments have also been adopted for class variables and instance variables, this PEP also discusses the use of type annotations for those variables.

**From the PEP text:**

```python
# 'primes' is a list of integers primes = [] # type: List[int] # 'captain' is a string (Note: initial value is a problem) captain = ... # type: str class Starship : # 'stats' is a class variable stats = {} # type: Dict[str, int]
```
```python
primes : List [ int ] = [] captain : str # Note: no initial value! class Starship : stats : ClassVar [ Dict [ str , int ]] = {}
```


## PEP 604 — Allow writing union types as X \| Y

| | |
|---|---|
| status | **Final** |
| Python version | 3.10, released 2021-10-04 |
| mining window | 2020-10-04 → 2022-10-04 |
| topic | Typing |
| created | 28-Aug-2019 |
| SIM detector | union-syntax |
| rate computable | **yes** |
| `__future__` | `from __future__ import annotations` |
| `typing_extensions` | not mentioned |
| deprecation language | absent |

**Abstract** (quoted from the PEP):

> This PEP proposes overloading the | operator on types to allow writing Union[X, Y] as X | Y , and allows it to appear in isinstance and issubclass calls.

**From the PEP text:**

```python
annotation: name_type name_type: NAME (args)? args: '[' paramslist ']' paramslist: annotation (',' annotation)* [',']
```
```python
isinstance ( 5 , int | str ) issubclass ( bool , int | float )
```


## PEP 673 — Self Type

| | |
|---|---|
| status | **Final** |
| Python version | 3.11, released 2022-10-24 |
| mining window | 2021-10-24 → 2023-10-24 |
| topic | Typing |
| created | 10-Nov-2021 |
| SIM detector | **none yet** |
| rate computable | unknown |
| `__future__` | not mentioned in the PEP |
| `typing_extensions` | not mentioned |
| deprecation language | absent |

**Abstract** (quoted from the PEP):

> This PEP introduces a simple and intuitive way to annotate methods that return an instance of their class. This behaves the same as the TypeVar -based approach specified in PEP 484 but is more concise and easier to follow.

**From the PEP text:**

```python
class Shape : def set_scale ( self , scale : float ): self . scale = scale return self Shape () . set_scale ( 0.5 ) # => should be Shape
```
```python
class Shape : def set_scale ( self , scale : float ) -> Shape : self . scale = scale return self Shape () . set_scale ( 0.5 ) # => Shape
```


## PEP 695 — Type Parameter Syntax

| | |
|---|---|
| status | **Final** |
| Python version | 3.12, released 2023-10-02 |
| mining window | 2022-10-02 → 2024-10-02 |
| topic | Typing |
| created | 15-Jun-2022 |
| SIM detector | **none yet** |
| rate computable | unknown |
| `__future__` | not mentioned in the PEP |
| `typing_extensions` | not mentioned |
| deprecation language | present |

**Abstract** (quoted from the PEP):

> This PEP specifies an improved syntax for specifying type parameters within a generic class, function, or type alias. It also introduces a new statement for declaring type aliases.

**From the PEP text:**

```python
from typing import Generic , TypeVar _T_co = TypeVar ( "_T_co" , covariant = True , bound = str ) class ClassA ( Generic [ _T_co ]): def method1 ( self ) -> _T_co : ...
```
```python
class ClassA [ T : str ]: def method1 ( self ) -> T : ...
```


---

# Scheduled


## PEP 8 — Style Guide for Python Code

| | |
|---|---|
| status | **Active** |
| Python version | —, released — |
| mining window | — → — |
| topic | — |
| created | 05-Jul-2001 |
| SIM detector | 15 idioms (style) |
| rate computable | yes |
| `__future__` | `from __future__ import barry_as_FLUFL` |
| `typing_extensions` | not mentioned |
| deprecation language | absent |

**From the PEP text:**

```python
# Correct: # Aligned with opening delimiter. foo = long_function_name ( var_one , var_two , var_three , var_four ) # Add 4 spaces (an extra level of indentation) to distinguish arguments from the rest. def long_function_name ( var_one , var_two , var_three , var_four ): print ( var_one ) # Hanging indents should add a level. foo = long_function_name ( var_one , var_two , var_three , var_four )
```
```python
# Wrong: # Arguments on first line forbidden when not using vertical alignment. foo = long_function_name ( var_one , var_two , var_three , var_four ) # Further indentation required as indentation is not distinguishable. def long_function_name ( var_one , var_two , var_three , var_four ): print ( var_one )
```


## PEP 544 — Protocols: Structural subtyping (static duck typing)

| | |
|---|---|
| status | **Final** |
| Python version | 3.8, released 2019-10-14 |
| mining window | 2018-10-14 → 2020-10-14 |
| topic | Typing |
| created | 05-Mar-2017 |
| SIM detector | protocol, runtime-checkable-protocol |
| rate computable | no |
| `__future__` | not mentioned in the PEP |
| `typing_extensions` | mentioned |
| deprecation language | absent |

**Abstract** (quoted from the PEP):

> Type hints introduced in PEP 484 can be used to specify type metadata for static type checkers and other third party tools. However, PEP 484 only specifies the semantics of nominal subtyping. In this PEP we specify static and runtime semantics of protocol classes that will provide a support for structural subtyping (static duck typing).

**From the PEP text:**

```python
from typing import Sized , Iterable , Iterator class Bucket ( Sized , Iterable [ int ]): ... def __len__ ( self ) -> int : ... def __iter__ ( self ) -> Iterator [ int ]: ...
```
```python
from typing import Iterator , Iterable class Bucket : ... def __len__ ( self ) -> int : ... def __iter__ ( self ) -> Iterator [ int ]: ... def collect ( items : Iterable [ int ]) -> int : ... result : int = collect ( Bucket ()) # Passes type check
```


## PEP 560 — Core support for typing module and generic types

| | |
|---|---|
| status | **Final** |
| Python version | 3.7, released 2018-06-27 |
| mining window | 2017-06-27 → 2019-06-27 |
| topic | Typing |
| created | 03-Sep-2017 |
| SIM detector | **none yet** |
| rate computable | unknown |
| `__future__` | not mentioned in the PEP |
| `typing_extensions` | not mentioned |
| deprecation language | absent |

**Abstract** (quoted from the PEP):

> Initially PEP 484 was designed in such way that it would not introduce any changes to the core CPython interpreter. Now type hints and the typing module are extensively used by the community, e.g. PEP 526 and PEP 557 extend the usage of type hints, and the backport of typing on PyPI has 1M downloads/month. Therefore, this restriction can be removed. It is proposed to add two special methods __class_getitem__ and __mro_entries__ to the core CPython for better support of generic types.

**From the PEP text:**

```python
class AdHocMeta ( GenericMeta , LibraryMeta ): pass class UserClass ( LibraryBase , Generic [ T ], metaclass = AdHocMeta ): ...
```
```python
class MyList : def __getitem__ ( self , index ): return index + 1 def __class_getitem__ ( cls , item ): return f " { cls . __name__ } [ { item . __name__ } ]" class MyOtherList ( MyList ): pass assert MyList ()[ 0 ] == 1 assert MyList [ int ] == "MyList[int]" assert MyOtherList ()[ 0 ] == 1 assert MyOtherList [ int ] == "MyOtherList[int]"
```


## PEP 561 — Distributing and Packaging Type Information

| | |
|---|---|
| status | **Final** |
| Python version | 3.7, released 2018-06-27 |
| mining window | 2017-06-27 → 2019-06-27 |
| topic | Packaging , Typing |
| created | 09-Sep-2017 |
| SIM detector | **none yet** |
| rate computable | unknown |
| `__future__` | not mentioned in the PEP |
| `typing_extensions` | not mentioned |
| deprecation language | absent |

**Abstract** (quoted from the PEP):

> PEP 484 introduced type hinting to Python, with goals of making typing gradual and easy to adopt. Currently, typing information must be distributed manually. This PEP provides a standardized means to leverage existing tooling to package and distribute type information with minimal work and an ordering for type checkers to resolve modules and collect this information for type checking.

**From the PEP text:**

```python
setup ( ... , package_data = { 'foopkg' : [ 'py.typed' ], }, ... , )
```
```python
shapes-stubs └── polygons └── pentagon └── __init__.pyi shapes-stubs └── polygons └── hexagon └── __init__.pyi
```


## PEP 589 — TypedDict: Type Hints for Dictionaries with a Fixed Set of Keys

| | |
|---|---|
| status | **Final** |
| Python version | 3.8, released 2019-10-14 |
| mining window | 2018-10-14 → 2020-10-14 |
| topic | Typing |
| created | 20-Mar-2019 |
| SIM detector | typed-dict |
| rate computable | no |
| `__future__` | not mentioned in the PEP |
| `typing_extensions` | mentioned |
| deprecation language | absent |

**Abstract** (quoted from the PEP):

> PEP 484 defines the type Dict[K, V] for uniform dictionaries, where each value has the same type, and arbitrary key values are supported. It doesn’t properly support the common pattern where the type of a dictionary value depends on the string value of the key. This PEP proposes a type constructor typing.TypedDict to support the use case where a dictionary object has a specific set of string keys, each with a value of a specific type. Here is an example where PEP 484 doesn’t allow us to annotate satisfactorily: movie = { 'name' : 'Blade Runner' , 'year' : 1982 } This PEP proposes the addition of a new type constructor, called TypedDict , to allow the type of movie to be represented precisely: from typing import TypedDict class Movie ( TypedDict ): name : str year : int Now a type checker should accept this code: movie : Movie = { 'name' : 'Blade Runner' , 'year' : 1982 }

**From the PEP text:**

```python
movie = { 'name' : 'Blade Runner' , 'year' : 1982 }
```
```python
from typing import TypedDict class Movie ( TypedDict ): name : str year : int
```


## PEP 591 — Adding a final qualifier to typing

| | |
|---|---|
| status | **Final** |
| Python version | 3.8, released 2019-10-14 |
| mining window | 2018-10-14 → 2020-10-14 |
| topic | Typing |
| created | 15-Mar-2019 |
| SIM detector | **none yet** |
| rate computable | unknown |
| `__future__` | not mentioned in the PEP |
| `typing_extensions` | mentioned |
| deprecation language | absent |

**Abstract** (quoted from the PEP):

> This PEP proposes a “final” qualifier to be added to the typing module—in the form of a final decorator and a Final type annotation—to serve three related purposes: Declaring that a method should not be overridden Declaring that a class should not be subclassed Declaring that a variable or attribute should not be reassigned

**From the PEP text:**

```python
from typing import final @final class Base : ... class Derived ( Base ): # Error: Cannot inherit from final class "Base" ...
```
```python
from typing import final class Base : @final def foo ( self ) -> None : ... class Derived ( Base ): def foo ( self ) -> None : # Error: Cannot override final attribute "foo" # (previously declared in base class "Base") ...
```


## PEP 593 — Flexible function and variable annotations

| | |
|---|---|
| status | **Final** |
| Python version | 3.9, released 2020-10-05 |
| mining window | 2019-10-05 → 2021-10-05 |
| topic | Typing |
| created | 26-Apr-2019 |
| SIM detector | **none yet** |
| rate computable | unknown |
| `__future__` | not mentioned in the PEP |
| `typing_extensions` | not mentioned |
| deprecation language | absent |

**Abstract** (quoted from the PEP):

> This PEP introduces a mechanism to extend the type annotations from PEP 484 with arbitrary metadata.

**From the PEP text:**

```python
Currency = Annotated [ TypedDict ( 'Currency' , { 'dollars' : float , 'pounds' : float }, total = False ), TaggedUnion , ]
```
```python
Annotated [ int , ValueRange ( 3 , 10 ), ctype ( "char" )]
```


## PEP 612 — Parameter Specification Variables

| | |
|---|---|
| status | **Final** |
| Python version | 3.10, released 2021-10-04 |
| mining window | 2020-10-04 → 2022-10-04 |
| topic | Typing |
| created | 18-Dec-2019 |
| SIM detector | **none yet** |
| rate computable | unknown |
| `__future__` | not mentioned in the PEP |
| `typing_extensions` | not mentioned |
| deprecation language | absent |

**Abstract** (quoted from the PEP):

> There currently are two ways to specify the type of a callable, the Callable[[int, str], bool] syntax defined in PEP 484 , and callback protocols from PEP 544 . Neither of these support forwarding the parameter types of one callable over to another callable, making it difficult to annotate function decorators. This PEP proposes typing.ParamSpec and typing.Concatenate to support expressing these kinds of relationships.

**From the PEP text:**

```python
class Request : ... def with_request ( f : Callable [ ... , R ]) -> Callable [ ... , R ]: def inner ( * args : object , ** kwargs : object ) -> R : return f ( Request (), * args , ** kwargs ) return inner @with_request def takes_int_str ( request : Request , x : int , y : str ) -> int : # use request return x + 7 takes_int_str ( 1 , "A" ) takes_int_str ( "B" , 2 ) # fails at runtime
```
```python
from typing import ParamSpec P = ParamSpec ( "P" ) # Accepted P = ParamSpec ( "WrongName" ) # Rejected because P =/= WrongName
```


## PEP 613 — Explicit Type Aliases

| | |
|---|---|
| status | **Final** |
| Python version | 3.10, released 2021-10-04 |
| mining window | 2020-10-04 → 2022-10-04 |
| topic | Typing |
| created | 21-Jan-2020 |
| SIM detector | **none yet** |
| rate computable | unknown |
| `__future__` | not mentioned in the PEP |
| `typing_extensions` | not mentioned |
| deprecation language | absent |

**Abstract** (quoted from the PEP):

> Type aliases are user-specified types which may be as complex as any type hint, and are specified with a simple variable assignment on a module top level. This PEP formalizes a way to explicitly declare an assignment as a type alias.

**From the PEP text:**

```python
MyType = "ClassName" def foo () -> MyType : ...
```
```python
MyType : TypeAlias = "ClassName" def foo () -> MyType : ...
```


## PEP 646 — Variadic Generics

| | |
|---|---|
| status | **Final** |
| Python version | 3.11, released 2022-10-24 |
| mining window | 2021-10-24 → 2023-10-24 |
| topic | Typing |
| created | 16-Sep-2020 |
| SIM detector | **none yet** |
| rate computable | unknown |
| `__future__` | not mentioned in the PEP |
| `typing_extensions` | not mentioned |
| deprecation language | absent |

**Abstract** (quoted from the PEP):

> PEP 484 introduced TypeVar , enabling creation of generics parameterised with a single type. In this PEP, we introduce TypeVarTuple , enabling parameterisation with an arbitrary number of types - that is, a variadic type variable, enabling variadic generics. This enables a wide variety of use cases. In particular, it allows the type of array-like structures in numerical computing libraries such as NumPy and TensorFlow to be parameterised with the array shape , enabling static type checkers to catch shape-related bugs in code that uses these libraries.

**From the PEP text:**

```python
def to_gray ( videos : Array ): ...
```
```python
def to_gray ( videos : Array [ Time , Batch , Height , Width , Channels ]): ...
```


## PEP 647 — User-Defined Type Guards

| | |
|---|---|
| status | **Final** |
| Python version | 3.10, released 2021-10-04 |
| mining window | 2020-10-04 → 2022-10-04 |
| topic | Typing |
| created | 07-Oct-2020 |
| SIM detector | **none yet** |
| rate computable | unknown |
| `__future__` | not mentioned in the PEP |
| `typing_extensions` | not mentioned |
| deprecation language | absent |

**Abstract** (quoted from the PEP):

> This PEP specifies a way for programs to influence conditional type narrowing employed by a type checker based on runtime checks.

**From the PEP text:**

```python
def is_str_list ( val : List [ object ]) -> bool : """Determines whether all objects in the list are strings""" return all ( isinstance ( x , str ) for x in val ) def func1 ( val : List [ object ]): if is_str_list ( val ): print ( " " . join ( val )) # Error: invalid type
```
```python
from typing import TypeGuard def is_str_list ( val : List [ object ]) -> TypeGuard [ List [ str ]]: """Determines whether all objects in the list are strings""" return all ( isinstance ( x , str ) for x in val )
```


## PEP 655 — Marking individual TypedDict items as required or potentially-missing

| | |
|---|---|
| status | **Final** |
| Python version | 3.11, released 2022-10-24 |
| mining window | 2021-10-24 → 2023-10-24 |
| topic | Typing |
| created | 30-Jan-2021 |
| SIM detector | **none yet** |
| rate computable | unknown |
| `__future__` | `from __future__ import annotations` |
| `typing_extensions` | mentioned |
| deprecation language | present |

**Abstract** (quoted from the PEP):

> PEP 589 defines notation for declaring a TypedDict with all required keys and notation for defining a TypedDict with all potentially-missing keys , however it does not provide a mechanism to declare some keys as required and others as potentially-missing. This PEP introduces two new notations: Required[] , which can be used on individual items of a TypedDict to mark them as required, and NotRequired[] , which can be used on individual items to mark them as potentially-missing. This PEP makes no Python grammar changes. Correct usage of required and potentially-missing keys of TypedDicts is intended to be enforced only by static type checkers and need not be enforced by Python itself at runtime.

**From the PEP text:**

```python
class _MovieBase ( TypedDict ): # implicitly total=True title : str class Movie ( _MovieBase , total = False ): year : int
```
```python
class Movie ( TypedDict ): title : str year : NotRequired [ int ]
```


## PEP 675 — Arbitrary Literal String Type

| | |
|---|---|
| status | **Final** |
| Python version | 3.11, released 2022-10-24 |
| mining window | 2021-10-24 → 2023-10-24 |
| topic | Typing |
| created | 30-Nov-2021 |
| SIM detector | **none yet** |
| rate computable | unknown |
| `__future__` | not mentioned in the PEP |
| `typing_extensions` | mentioned |
| deprecation language | absent |

**Abstract** (quoted from the PEP):

> There is currently no way to specify, using type annotations, that a function parameter can be of any literal string type. We have to specify a precise literal string type, such as Literal["foo"] . This PEP introduces a supertype of literal string types: LiteralString . This allows a function to accept arbitrary literal string types, such as Literal["foo"] or Literal["bar"] .

**From the PEP text:**

```python
def query_user ( conn : Connection , user_id : str ) -> User : query = f "SELECT * FROM data WHERE user_id = { user_id } " conn . execute ( query ) ... # Transform data to a User object and return it query_user ( conn , "user123" ) # OK.
```
```python
# Delete the table. query_user ( conn , "user123; DROP TABLE data;" ) # Fetch all users (since 1 = 1 is always true). query_user ( conn , "user123 OR 1 = 1" )
```


## PEP 681 — Data Class Transforms

| | |
|---|---|
| status | **Final** |
| Python version | 3.11, released 2022-10-24 |
| mining window | 2021-10-24 → 2023-10-24 |
| topic | Typing |
| created | 02-Dec-2021 |
| SIM detector | **none yet** |
| rate computable | unknown |
| `__future__` | not mentioned in the PEP |
| `typing_extensions` | not mentioned |
| deprecation language | absent |

**Abstract** (quoted from the PEP):

> PEP 557 introduced the dataclass to the Python stdlib. Several popular libraries have behaviors that are similar to dataclasses, but these behaviors cannot be described using standard type annotations. Such projects include attrs, pydantic, and object relational mapper (ORM) packages such as SQLAlchemy and Django. Most type checkers, linters and language servers have full support for dataclasses. This proposal aims to generalize this functionality and provide a way for third-party libraries to indicate that certain decorator functions, classes, and metaclasses provide behaviors similar to dataclasses. These behaviors include: Synthesizing an __init__ method based on declared data fields. Optionally synthesizing __eq__ , __ne__ , __lt__ , __le__ , __gt__ and __ge__ methods. Supporting “frozen” classes, a way to enforce immutability during static type checking. Supporting “field specifiers”, which describe attributes of individual fields that a static type checker must be aware of, such as whether a default value is provided for the field. The full behavior of the stdlib dataclass is described in the Python documentation . This proposal does not affect CPython directly except for the addition of a dataclass_transform decorator in typing.py .

**From the PEP text:**

```python
# Using positional arguments c1 = CustomerModel ( 327 , "John Smith" ) # Using keyword arguments c2 = CustomerModel ( id = 327 , name = "John Smith" ) # These calls will generate runtime errors and should be flagged as # errors by a static type checker. c3 = CustomerModel () c4 = CustomerModel ( 327 , first_name = "John" ) c5 = CustomerModel ( 327 , "John Smith" , 0 )
```
```python
# The ``ModelBase`` class is defined by a library. This could be in # a type stub or inline. @typing . dataclass_transform () class ModelBase : ... # The ``ModelBase`` class can now be used to create new model # subclasses, like this: class CustomerModel ( ModelBase ): id : int name : str
```


## PEP 688 — Making the buffer protocol accessible in Python

| | |
|---|---|
| status | **Final** |
| Python version | 3.12, released 2023-10-02 |
| mining window | 2022-10-02 → 2024-10-02 |
| topic | Typing |
| created | 23-Apr-2022 |
| SIM detector | **none yet** |
| rate computable | unknown |
| `__future__` | not mentioned in the PEP |
| `typing_extensions` | mentioned |
| deprecation language | present |

**Abstract** (quoted from the PEP):

> This PEP proposes a Python-level API for the buffer protocol, which is currently accessible only to C code. This allows type checkers to evaluate whether objects implement the protocol.

**From the PEP text:**

```python
def need_buffer ( b : Buffer ) -> memoryview : return memoryview ( b ) need_buffer ( b "xy" ) # ok need_buffer ( "xy" ) # rejected by static type checkers
```
```python
>>> from collections.abc import Buffer >>> isinstance ( b "xy" , Buffer ) True >>> issubclass ( bytes , Buffer ) True >>> issubclass ( memoryview , Buffer ) True >>> isinstance ( "xy" , Buffer ) False >>> issubclass ( str , Buffer ) False
```


## PEP 692 — Using TypedDict for more precise **kwargs typing

| | |
|---|---|
| status | **Final** |
| Python version | 3.12, released 2023-10-02 |
| mining window | 2022-10-02 → 2024-10-02 |
| topic | Typing |
| created | 29-May-2022 |
| SIM detector | **none yet** |
| rate computable | unknown |
| `__future__` | not mentioned in the PEP |
| `typing_extensions` | not mentioned |
| deprecation language | absent |

**Abstract** (quoted from the PEP):

> Currently **kwargs can be type hinted as long as all of the keyword arguments specified by them are of the same type. However, that behaviour can be very limiting. Therefore, in this PEP we propose a new way to enable more precise **kwargs typing. The new approach revolves around using TypedDict to type **kwargs that comprise keyword arguments of different types.

**From the PEP text:**

```python
def foo ( ** kwargs : str ) -> None : ...
```
```python
class Movie ( TypedDict ): name : str year : int def foo ( ** kwargs : Movie ) -> None : ...
```


## PEP 696 — Type Defaults for Type Parameters

| | |
|---|---|
| status | **Final** |
| Python version | 3.13, released 2024-10-07 |
| mining window | 2023-10-07 → 2025-10-07 |
| topic | Typing |
| created | 14-Jul-2022 |
| SIM detector | **none yet** |
| rate computable | unknown |
| `__future__` | not mentioned in the PEP |
| `typing_extensions` | not mentioned |
| deprecation language | absent |

**Abstract** (quoted from the PEP):

> This PEP introduces the concept of type defaults for type parameters, including TypeVar , ParamSpec , and TypeVarTuple , which act as defaults for type parameters for which no type is specified. Default type argument support is available in some popular languages such as C++, TypeScript, and Rust. A survey of type parameter syntax in some common languages has been conducted by the author of PEP 695 and can be found in its Appendix A .

**From the PEP text:**

```python
T = TypeVar ( "T" , default = int ) # This means that if no type is specified T = int @dataclass class Box ( Generic [ T ]): value : T | None = None reveal_type ( Box ()) # type is Box[int] reveal_type ( Box ( value = "Hello World!" )) # type is Box[str]
```
```python
YieldT = TypeVar ( "YieldT" ) SendT = TypeVar ( "SendT" , default = None ) ReturnT = TypeVar ( "ReturnT" , default = None ) class Generator ( Generic [ YieldT , SendT , ReturnT ]): ... Generator [ int ] == Generator [ int , None ] == Generator [ int , None , None ]
```


## PEP 698 — Override Decorator for Static Typing

| | |
|---|---|
| status | **Final** |
| Python version | 3.12, released 2023-10-02 |
| mining window | 2022-10-02 → 2024-10-02 |
| topic | Typing |
| created | 05-Sep-2022 |
| SIM detector | **none yet** |
| rate computable | unknown |
| `__future__` | not mentioned in the PEP |
| `typing_extensions` | not mentioned |
| deprecation language | absent |

**Abstract** (quoted from the PEP):

> This PEP proposes adding an @override decorator to the Python type system. This will allow type checkers to prevent a class of bugs that occur when a base class changes methods that are inherited by derived classes.

**From the PEP text:**

```python
class Parent : def foo ( self , x : int ) -> int : return x class Child ( Parent ): def foo ( self , x : int ) -> int : return x + 1 def parent_callsite ( parent : Parent ) -> None : parent . foo ( 1 ) def child_callsite ( child : Child ) -> None : child . foo ( 1 )
```
```python
from typing import override class Parent : def foo ( self ) -> int : return 1 def bar ( self , x : str ) -> str : return x class Child ( Parent ): @override def foo ( self ) -> int : return 2 @override def baz ( self ) -> int : # Type check error: no matching signature in ancestor return 1
```


## PEP 702 — Marking deprecations using the type system

| | |
|---|---|
| status | **Final** |
| Python version | 3.13, released 2024-10-07 |
| mining window | 2023-10-07 → 2025-10-07 |
| topic | Typing |
| created | 30-Dec-2022 |
| SIM detector | **none yet** |
| rate computable | unknown |
| `__future__` | not mentioned in the PEP |
| `typing_extensions` | mentioned |
| deprecation language | present |

**Abstract** (quoted from the PEP):

> This PEP adds an @warnings.deprecated() decorator that marks a class or function as deprecated, enabling static checkers to warn when it is used. By default, this decorator will also raise a runtime DeprecationWarning .


## PEP 705 — TypedDict: Read-only items

| | |
|---|---|
| status | **Final** |
| Python version | 3.13, released 2024-10-07 |
| mining window | 2023-10-07 → 2025-10-07 |
| topic | Typing |
| created | 07-Nov-2022 |
| SIM detector | **none yet** |
| rate computable | unknown |
| `__future__` | not mentioned in the PEP |
| `typing_extensions` | not mentioned |
| deprecation language | absent |

**Abstract** (quoted from the PEP):

> PEP 589 defines the structural type TypedDict for dictionaries with a fixed set of keys. As TypedDict is a mutable type, it is difficult to correctly annotate methods which accept read-only parameters in a way that doesn’t prevent valid inputs. This PEP proposes a new type qualifier, typing.ReadOnly , to support these usages. It makes no Python grammar changes. Correct usage of read-only keys of TypedDicts is intended to be enforced only by static type checkers, and will not be enforced by Python itself at runtime.

**From the PEP text:**

```python
def movie_string ( movie : Movie ) -> str : if movie . get ( "year" ) is None : return movie [ "name" ] else : return f ' { movie [ "name" ] } ( { movie [ "year" ] } )'
```
```python
from typing import NotRequired , TypedDict class Movie ( TypedDict ): name : str year : NotRequired [ int | None ]
```


## PEP 742 — Narrowing types with TypeIs

| | |
|---|---|
| status | **Final** |
| Python version | 3.13, released 2024-10-07 |
| mining window | 2023-10-07 → 2025-10-07 |
| topic | Typing |
| created | 07-Feb-2024 |
| replaces | PEP 724 |
| SIM detector | **none yet** |
| rate computable | unknown |
| `__future__` | not mentioned in the PEP |
| `typing_extensions` | mentioned |
| deprecation language | present |

**Abstract** (quoted from the PEP):

> This PEP proposes a new special form, TypeIs , to allow annotating functions that can be used to narrow the type of a value, similar to the builtin isinstance() . Unlike the existing typing.TypeGuard special form, TypeIs can narrow the type in both the if and else branches of a conditional.

**From the PEP text:**

```python
from typing import assert_type , TypeGuard def is_str ( x : object ) -> TypeGuard [ str ]: return isinstance ( x , str ) def f ( x : object ) -> None : if is_str ( x ): assert_type ( x , str ) else : assert_type ( x , object )
```
```python
def isawaitable ( object : object ) -> TypeGuard [ Awaitable [ Any ]]: ...
```


## PEP 749 — Implementing PEP 649

| | |
|---|---|
| status | **Final** |
| Python version | 3.14, released 2025-10-07 |
| mining window | 2024-10-07 → 2026-10-07 |
| topic | Typing |
| created | 28-May-2024 |
| SIM detector | **none yet** |
| rate computable | unknown |
| `__future__` | `from __future__ import annotations` |
| `typing_extensions` | mentioned |
| deprecation language | present |

**Abstract** (quoted from the PEP):

> This PEP supplements PEP 649 by providing various tweaks and additions to its specification: from __future__ import annotations ( PEP 563 ) will continue to exist with its current behavior at least until Python 3.13 reaches its end-of-life. Subsequently, it will be deprecated and eventually removed. A new standard library module, annotationlib , is added to provide tooling for annotations. It will include the get_annotations() function, an enum for annotation formats, a ForwardRef class, and a helper function for calling __annotate__ functions. Annotations in the REPL are lazily evaluated, just like other module-level annotations. We specify the behavior of wrapper objects that provide annotations, such as classmethod() and code that uses functools.wraps() . There will not be a code flag for marking __annotate__ functions that can be run in a “fake globals” environment. Instead, we add a fourth format, VALUE_WITH_FAKE_GLOBALS , to allow third-party implementors of annotate functions to indicate what formats they support. Deleting the __annotations__ attribute directly will also clear __annotate__ . We add functionality to allow evaluating type alias values and type parameter bounds and defaults (which were added by PEP 695 and PEP 696 ) using PEP 649-like semantics. The SOURCE format is renamed to STRING to improve clarity and reduce the risk of user confusion. Conditionally de

**From the PEP text:**

```python
a : X | None = None class X : ...
```
```python
>>> x : int >>> __annotate__ ( 1 ) {'x': <class 'int'>} >>> y : str >>> __annotate__ ( 1 ) {'y': <class 'str'>} >>> z : doesntexist >>> __annotate__ ( 1 ) Traceback (most recent call last): File "<python-input-5>", line 1, in <module> __annotate__(1) ~~~~~~~~~~~~^^^ File "<python-input-4>", line 1, in __annotate__ z : doesntexist ^^^^^^^^^^^ NameError: name 'doesntexist' is not defined
```


---

# Proposed additions


## PEP 563 — Postponed Evaluation of Annotations

| | |
|---|---|
| status | **Superseded** |
| Python version | 3.7, released 2018-06-27 |
| mining window | 2017-06-27 → 2019-06-27 |
| topic | Typing |
| created | 08-Sep-2017 |
| **superseded by** | **PEP 649 , 749** |
| SIM detector | **none yet** |
| rate computable | unknown |
| `__future__` | `from __future__ import annotations` |
| `typing_extensions` | not mentioned |
| deprecation language | present |

**Abstract** (quoted from the PEP):

> PEP 3107 introduced syntax for function annotations, but the semantics were deliberately left undefined. PEP 484 introduced a standard meaning to annotations: type hints. PEP 526 defined variable annotations, explicitly tying them with the type hinting use case. This PEP proposes changing function annotations and variable annotations so that they are no longer evaluated at function definition time. Instead, they are preserved in __annotations__ in string form. This change is being introduced gradually, starting with a __future__ import in Python 3.7.

**From the PEP text:**

```python
from __future__ import annotations
```
```python
cls_globals = vars ( sys . modules [ SomeClass . __module__ ])
```


## PEP 585 — Type Hinting Generics In Standard Collections

| | |
|---|---|
| status | **Final** |
| Python version | 3.9, released 2020-10-05 |
| mining window | 2019-10-05 → 2021-10-05 |
| topic | Typing |
| created | 03-Mar-2019 |
| SIM detector | builtin-generics, abc-imports |
| rate computable | yes |
| `__future__` | `from __future__ import annotations` |
| `typing_extensions` | not mentioned |
| deprecation language | present |

**Abstract** (quoted from the PEP):

> Static typing as defined by PEPs 484, 526, 544, 560, and 563 was built incrementally on top of the existing Python runtime and constrained by existing syntax and runtime behavior. This led to the existence of a duplicated collection hierarchy in the typing module due to generics (for example typing.List and the built-in list ). This PEP proposes to enable support for the generics syntax in all standard collections currently available in the typing module.

**From the PEP text:**

```python
from __future__ import annotations def find ( haystack : dict [ str , list [ int ]]) -> int : ...
```
```python
>>> list [ str ] list[str] >>> tuple [ int , ... ] tuple[int, ...] >>> ChainMap [ str , list [ str ]] collections.ChainMap[str, list[str]]
```


## PEP 586 — Literal Types

| | |
|---|---|
| status | **Final** |
| Python version | 3.8, released 2019-10-14 |
| mining window | 2018-10-14 → 2020-10-14 |
| topic | Typing |
| created | 14-Mar-2019 |
| SIM detector | **none yet** |
| rate computable | unknown |
| `__future__` | `from __future__ import unicode_literals` |
| `typing_extensions` | mentioned |
| deprecation language | absent |

**Abstract** (quoted from the PEP):

> This PEP proposes adding Literal types to the PEP 484 ecosystem. Literal types indicate that some expression has literally a specific value. For example, the following function will accept only expressions that have literally the value “4”: from typing import Literal def accepts_only_four ( x : Literal [ 4 ]) -> None : pass accepts_only_four ( 4 ) # OK accepts_only_four ( 19 ) # Rejected

**From the PEP text:**

```python
from typing import Literal def accepts_only_four ( x : Literal [ 4 ]) -> None : pass accepts_only_four ( 4 ) # OK accepts_only_four ( 19 ) # Rejected
```
```python
Literal [ 26 ] Literal [ 0x1A ] # Exactly equivalent to Literal[26] Literal [ - 4 ] Literal [ "hello world" ] Literal [ b "hello world" ] Literal [ u "hello world" ] Literal [ True ] Literal [ Color . RED ] # Assuming Color is some enum Literal [ None ]
```


## PEP 649 — Deferred Evaluation Of Annotations Using Descriptors

| | |
|---|---|
| status | **Final** |
| Python version | 3.14, released 2025-10-07 |
| mining window | 2024-10-07 → 2026-10-07 |
| topic | Typing |
| created | 11-Jan-2021 |
| replaces | PEP 563 |
| SIM detector | **none yet** |
| rate computable | unknown |
| `__future__` | `from __future__ import annotations` |
| `typing_extensions` | not mentioned |
| deprecation language | present |

**Abstract** (quoted from the PEP):

> Annotations are a Python technology that allows expressing type information and other metadata about Python functions, classes, and modules. But Python’s original semantics for annotations required them to be eagerly evaluated, at the time the annotated object was bound. This caused chronic problems for static type analysis users using “type hints”, due to forward-reference and circular-reference problems. Python solved this by accepting PEP 563 , incorporating a new approach called “stringized annotations” in which annotations were automatically converted into strings by Python. This solved the forward-reference and circular-reference problems, and also fostered intriguing new uses for annotation metadata. But stringized annotations in turn caused chronic problems for runtime users of annotations. This PEP proposes a new and comprehensive third approach for representing and computing annotations. It adds a new internal mechanism for lazily computing annotations on demand, via a new object method called __annotate__ . This approach, when combined with a novel technique for coercing annotation values into alternative formats, solves all the above problems, supports all existing use cases, and should foster future innovations in annotations.

**From the PEP text:**

```python
def foo ( x : int = 3 , y : MyType = None ) -> float : ... class MyType : ... foo_y_annotation = foo . __annotations__ [ 'y' ]
```
```python
annotations = { 'x' : int , 'y' : MyType , 'return' : float } def foo ( x = 3 , y = "abc" ): ... foo . __annotations__ = annotations class MyType : ... foo_y_annotation = foo . __annotations__ [ 'y' ]
```


## PEP 3107 — Function Annotations

| | |
|---|---|
| status | **Final** |
| Python version | 3.0, released 2008-12-03 |
| mining window | 2007-12-03 → 2009-12-03 |
| topic | — |
| created | 02-Dec-2006 |
| SIM detector | **none yet** |
| rate computable | unknown |
| `__future__` | not mentioned in the PEP |
| `typing_extensions` | not mentioned |
| deprecation language | absent |

**Abstract** (quoted from the PEP):

> This PEP introduces a syntax for adding arbitrary metadata annotations to Python functions [1] .

**From the PEP text:**

```python
def compile ( source : "something compilable" , filename : "where the compilable thing comes from" , mode : "is this a single statement or a suite?" ): ...
```
```python
def haul ( item : Haulable , * vargs : PackAnimal ) -> Distance : ...
```


---

## How to read the last three columns

- **`__future__`** — this column means *the PEP text mentions that import*, which is a lead,
  not a confirmation. Two are plainly incidental: PEP 8 matches `barry_as_FLUFL` (the April
  Fools' import) and PEP 586 matches `unicode_literals`. The real ones matter a lot: where a
  feature works under `from __future__ import annotations` (3.7+), code can use it **before**
  the release that defaults it. **PEP 604 is the live case in wave 1** — `X | Y` in annotation
  position is reachable well before 3.10. That is Dyer's anticipation mechanism, in Python,
  for our first paired idiom, and it moves that idiom's eligibility cut-off earlier.
  Each hit needs one manual read of the PEP to confirm before it is used.
- **`typing_extensions`** — if the PEP mentions it, the feature is reachable on older
  interpreters through a dependency. Eligibility is then a dependency question, not only a
  version question.
- **deprecates** — if the PEP deprecates a prior form, an adoption **rate** is computable
  (modern over modern + legacy). If it does not, there is no legacy counterpart and the idiom
  can only be reported as usage over potential-use sites.

