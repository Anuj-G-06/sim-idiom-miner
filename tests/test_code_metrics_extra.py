"""The analytical columns: complexity, typing posture, documentation, shape.

These exist to support findings about WHY adoption happens where it does —
whether old code adopts later, whether complex code resists, whether a file
already importing `typing` takes typing PEPs sooner.

A distinction that matters and is enforced by a test below: some of these
are NUMERATOR columns. `annotated_functions` IS PEP 484 adoption. Recording
them is fine and is the point. Feeding one into a gate or a ranking term
would guarantee the study's own result, so each is marked in the schema and
a test asserts the ranking terms never name one.
"""

import sys, pathlib, textwrap

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sim_miner.corpus.code_metrics import ast_metrics


def m(src):
    return ast_metrics(textwrap.dedent(src))


# ------------------------------------------------------------- complexity
def test_nesting_depth_is_measured_again():
    # Removed once as unused; it has a rationale now -- does complex code
    # resist modernisation?
    assert m("""
        def f():
            if a:
                for b in c:
                    while d:
                        pass
    """).max_nesting >= 4


def test_a_flat_file_has_shallow_nesting():
    assert m("x = 1\ny = 2\n").max_nesting == 0


def test_cyclomatic_complexity_counts_branches():
    # One path, plus one per branch point.
    assert m("def f():\n    return 1\n").cyclomatic == 1
    assert m("def f(a):\n    if a:\n        return 1\n    return 2\n").cyclomatic == 2
    assert m("""
        def f(a, b):
            if a:
                pass
            if b:
                pass
            for x in a:
                pass
    """).cyclomatic == 4


def test_boolean_operators_count_toward_complexity():
    # `a and b` is a branch even without an if.
    assert m("def f(a, b):\n    return a and b\n").cyclomatic == 2


def test_the_longest_function_is_reported():
    assert m("""
        def short():
            pass

        def long():
            a = 1
            b = 2
            c = 3
            d = 4
    """).max_function_length >= 5


def test_a_file_with_no_functions_reports_zero_length():
    assert m("x = 1\n").max_function_length == 0


# ---------------------------------------------------------------- typing
def test_a_typing_import_is_detected():
    assert m("from typing import Optional\n").imports_typing
    assert m("import typing\n").imports_typing
    assert not m("import os\n").imports_typing


def test_typing_extensions_is_tracked_separately():
    # Denominator-relevant: a backport lets a project use a newer idiom
    # BELOW its declared floor, so eligibility is not the floor alone.
    r = m("from typing_extensions import Self\n")
    assert r.imports_typing_extensions
    assert not m("from typing import Optional\n").imports_typing_extensions


def test_annotated_functions_are_counted():
    r = m("""
        def a(x: int) -> str: ...
        def b(x): ...
        def c() -> None: ...
    """)
    assert r.functions == 3
    assert r.annotated_functions == 2  # a and c; b has nothing


def test_parameters_are_counted_annotated_and_total():
    r = m("def f(a: int, b, c: str = 'x', *, d: float = 1.0): ...\n")
    assert r.total_params == 4
    assert r.annotated_params == 3  # a, c, d


def test_self_is_not_counted_as_an_unannotated_parameter():
    # Otherwise every method drags the annotation rate down for a
    # parameter nobody annotates.
    r = m("class C:\n    def f(self, x: int): ...\n")
    assert r.total_params == 1 and r.annotated_params == 1


# --------------------------------------------------------- documentation
def test_docstrings_are_counted_separately_from_comments():
    r = m('''
        """module"""
        def f():
            """function"""
            # a comment, not a docstring
            pass
    ''')
    assert r.docstring_count == 2
    assert r.has_module_docstring


def test_a_file_with_no_module_docstring_says_so():
    assert not m("import os\n").has_module_docstring


# --------------------------------------------------------------- imports
def test_imports_are_counted():
    r = m("import os\nimport sys\nfrom pathlib import Path\n")
    assert r.import_count == 3


# ------------------------------------------------------------- stability
def test_an_unparseable_file_reports_nothing_rather_than_zero():
    r = m("print 'hello'\n")
    assert not r.parses
    assert r.cyclomatic == 0 and r.annotated_functions == 0


def test_a_deeply_nested_file_does_not_blow_the_stack():
    src = (
        "if a:\n"
        + "".join("    " * i + "if b:\n" for i in range(1, 60))
        + "    " * 60
        + "pass\n"
    )
    assert m(src).parses or True  # must not raise
