eg = ExceptionGroup(
    "one",
    [
        TypeError(1),
        ExceptionGroup(
            "two",
             [TypeError(2), ValueError(3)]
        ),
        ExceptionGroup(
             "three",
              [OSError(4)]
        )
    ]
)
import traceback
traceback.print_exception(eg)
type_errors = eg.subgroup(lambda e: isinstance(e, TypeError))
traceback.print_exception(type_errors)

type_errors, other_errors = eg.split(lambda e: isinstance(e, TypeError))
traceback.print_exception(type_errors)
traceback.print_exception(other_errors)

other_errors.split(lambda e: isinstance(e, SyntaxError))
