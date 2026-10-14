class ClassA[AnyStr: (str, bytes)]: ...  # OK


class ClassB[T: ("ForwardReference", bytes)]: ...  # OK


class ClassC[T: ()]: ...  # Type checker error: two or more types required


class ClassD[T: (str,)]: ...  # Type checker error: two or more types required


t1 = (bytes, str)


class ClassE[T: t1]: ...  # Type checker error: literal tuple expression required
