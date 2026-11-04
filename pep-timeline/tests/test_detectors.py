"""Contract tests for the idiom detectors: modern, legacy, and must-not-fire cases."""

import textwrap

import pytest

from peptime.adoption.detectors import count_source


def c(src: str) -> dict:
    out = count_source(textwrap.dedent(src).encode())
    assert out["parsed"], out
    return out["counts"]


def test_fstring_vs_legacy_formatting():
    k = c('''
        name = "x"
        a = f"hi {name}"
        b = f"outer {f'inner {name}'}"
        d = "hi %s" % name
        e = "hi {}".format(name)
        g = b"raw %s" % b"x"
        log.info("lazy %s", name)
    ''')
    assert k["fstring_modern"] == 2          # nested f-string counts once
    assert k["fstring_legacy"] == 2          # bytes % and logging-style args are not str formatting


def test_union_syntax_only_in_annotations():
    k = c('''
        from typing import Optional, Union
        def f(a: int | None, b: Optional[str], c: "Union[int, str]") -> int | str | None: ...
        x: Optional[int] = None
        isinstance(v, int | str)
    ''')
    assert k["union_modern"] == 2            # a, and the return (a chained | counts once)
    assert k["union_legacy"] == 3            # b, c (string annotation parsed), x


def test_builtin_generics():
    k = c('''
        from typing import List, Dict
        import typing
        def f(a: list[int], b: List[int], c: typing.Dict[str, int]) -> dict[str, list[int]]: ...
    ''')
    assert k["generics_modern"] == 3         # list[int], dict[...], and the inner list[int]
    assert k["generics_legacy"] == 2


def test_variable_annotations_vs_type_comments():
    k = c('''
        x: int = 0
        y = 0  # type: int
        z = 0
    ''')
    assert k["varann_modern"] == 1
    assert k["varann_legacy"] == 1


def test_function_annotations_and_type_comment_signatures():
    k = c('''
        def a(x: int) -> int: return x
        def b(x):
            # type: (int) -> int
            return x
        def c(self, y): return y
        class K:
            def m(self): pass
            def n(self, v: int): pass
    ''')
    assert k["funcs"] == 5
    assert k["funcann_modern"] == 2          # a and K.n; `self` alone does not make m annotated
    assert k["funcann_legacy"] == 1          # b's signature type comment


def test_super_forms():
    k = c('''
        class A(B):
            def __init__(self):
                super().__init__()
                super(A, self).__init__()
    ''')
    assert (k["super_modern"], k["super_legacy"]) == (1, 1)


def test_pathlib_vs_os_path():
    k = c('''
        import os, pathlib
        from pathlib import Path
        p = Path("a") / "b"
        q = pathlib.Path("c")
        r = os.path.join("a", "b")
        s = os.path.exists(r)
        t = os.getcwd()
    ''')
    assert (k["pathlib_modern"], k["pathlib_legacy"]) == (2, 2)


def test_type_parameter_syntax_vs_typevar():
    k = c('''
        from typing import TypeVar
        T = TypeVar("T")
        def first[U](xs: list[U]) -> U: ...
        class Box[V]: ...
        type Pair = tuple[int, int]
    ''')
    assert (k["typeparams_modern"], k["typeparams_legacy"]) == (3, 1)


def test_usage_only_idioms():
    k = c('''
        from __future__ import annotations
        from dataclasses import dataclass
        import dataclasses
        @dataclass
        class A: x: int
        @dataclasses.dataclass(frozen=True)
        class B: y: int
        async def g(): await h()
        def p(a, /, b): ...
        if (n := len(a)) > 3: pass
        match cmd:
            case 1: pass
        s.removeprefix("x"); s.removesuffix("y")
        for a, b in zip(xs, ys, strict=True): pass
        try: pass
        except* ValueError: pass
    ''')
    assert k["dataclass"] == 2
    assert k["async_def"] == 1
    assert k["posonly"] == 1
    assert k["walrus"] == 1
    assert k["match"] == 1
    assert k["removeprefix"] == 2
    assert k["zip_strict"] == 1
    assert k["except_star"] == 1
    assert k["future_annotations"] == 1


def test_python2_file_is_reported_not_counted():
    out = count_source(b'print "hello"\n')
    assert out["parsed"] is False


@pytest.mark.parametrize("src", [b"x = 1\n", b""])
def test_trivial_files_parse(src):
    assert count_source(src)["parsed"]


def test_deep_but_parseable_trees_are_counted_exactly():
    # generated tables nest long `+` / `|` chains hundreds of BinOps deep
    chain = " + ".join(['f"{x}"'] * 800)
    k = c(f"y = {chain}\n")
    assert k["fstring_modern"] == 800
    union = " | ".join(["int"] * 800)
    k = c(f"def f(a: {union}): ...\n")
    assert k["union_modern"] == 1


def test_pathological_depth_is_reported_not_raised():
    out = count_source(("y = " + " + ".join(["1"] * 50000) + "\n").encode())
    assert out["parsed"] in (True, False)
    if not out["parsed"]:
        assert out["reason"] == "too deeply nested"
