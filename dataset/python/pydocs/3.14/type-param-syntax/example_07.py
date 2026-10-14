class ClassA[T: dict[str, int]]: ...  # OK


class ClassB[T: "ForwardReference"]: ...  # OK


class ClassC[V]:
    class ClassD[T: dict[str, V]]: ...  # Type checker error: generic type


class ClassE[T: [str, int]]: ...  # Type checker error: illegal expression form
