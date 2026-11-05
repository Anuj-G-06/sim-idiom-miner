"""AST detectors for PEP-introduced idioms. Standard library only.

`count_source(bytes)` parses one file and returns counters. PAIRED idioms count
a modern form and the legacy form it replaces, so adoption is a SHARE
(modern / (modern + legacy)); usage-only idioms have no legacy counterpart and
are reported per 1,000 lines of code.

Deliberately conservative - a detector fires only on forms it can identify
syntactically, never on guesses about types:

* `.format()` and `%` count only when the receiver is a str literal; `%` on
  bytes is excluded (f-strings cannot replace it), and logging-style
  `log.info("%s", x)` is not string formatting at all.
* annotation idioms (PEP 484/526/585/604/695) are counted only in annotation
  positions, including string annotations, which are parsed.
* os.path vs pathlib counts `os.path.<fn>(...)` calls against
  `Path(...)`/`pathlib.Path(...)` constructions - a proxy, stated as one.

Files that do not parse under the running interpreter's grammar (mostly
Python 2-only code) are reported as unparsed, never counted as zero.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass


@dataclass(frozen=True)
class Idiom:
    key: str
    pep: int
    label: str
    modern: str
    legacy: str | None   # None -> usage-only

    @property
    def paired(self) -> bool:
        return self.legacy is not None


IDIOMS: list[Idiom] = [
    Idiom("fstring", 498, "f-strings", 'f"{x}"', '"%s" % x  /  "{}".format(x)'),
    Idiom("funcann", 484, "Function annotations", "def f(x: int) -> int", "# type: (int) -> int  comment"),
    Idiom("varann", 526, "Variable annotations", "x: int = 0", "x = 0  # type: int"),
    Idiom("generics", 585, "Built-in generics", "list[int]", "typing.List[int]"),
    Idiom("union", 604, "X | Y unions", "int | None", "Optional[int] / Union[...]"),
    Idiom("super", 3135, "Zero-argument super()", "super()", "super(Cls, self)"),
    Idiom("pathlib", 428, "pathlib", "Path(...)", "os.path.<fn>(...)"),
    Idiom("typeparams", 695, "Type parameter syntax", "def f[T](...) / type X = ...", 'T = TypeVar("T")'),
    Idiom("async_def", 492, "async / await", "async def", None),
    Idiom("dataclass", 557, "Data classes", "@dataclass", None),
    Idiom("future_annotations", 563, "Postponed annotations", "from __future__ import annotations", None),
    Idiom("walrus", 572, "Assignment expressions", "(n := len(a))", None),
    Idiom("posonly", 570, "Positional-only parameters", "def f(a, /)", None),
    Idiom("removeprefix", 616, "removeprefix / removesuffix", 's.removeprefix("x")', None),
    Idiom("match", 634, "Structural pattern matching", "match / case", None),
    Idiom("zip_strict", 618, "zip(strict=True)", "zip(a, b, strict=True)", None),
    Idiom("except_star", 654, "Exception groups", "except* E", None),
]
BY_KEY = {i.key: i for i in IDIOMS}

COUNTERS = ["funcs", "loc"] + [f"{i.key}_modern" for i in IDIOMS if i.paired] \
    + [f"{i.key}_legacy" for i in IDIOMS if i.paired] + [i.key for i in IDIOMS if not i.paired]

_BUILTIN_GENERIC = {"list", "dict", "set", "frozenset", "tuple", "type"}
_TYPING_GENERIC = {"List", "Dict", "Set", "FrozenSet", "Tuple", "Type"}
_PATH_CTORS = {"Path", "PurePath", "PosixPath", "WindowsPath", "PurePosixPath", "PureWindowsPath"}


def _name(node: ast.AST) -> str | None:
    """Terminal name of a Name or dotted Attribute: typing.Optional -> 'Optional'."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def _is_str(node: ast.AST) -> bool:
    return isinstance(node, ast.Constant) and isinstance(node.value, str)


def _annotation_nodes(tree: ast.AST):
    """Every annotation expression in the module, string annotations parsed."""
    for node in ast.walk(tree):
        anns = []
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            a = node.args
            for arg in [*a.posonlyargs, *a.args, *a.kwonlyargs, a.vararg, a.kwarg]:
                if arg is not None and arg.annotation is not None:
                    anns.append(arg.annotation)
            if node.returns is not None:
                anns.append(node.returns)
        elif isinstance(node, ast.AnnAssign):
            anns.append(node.annotation)
        for ann in anns:
            if _is_str(ann):
                try:
                    ann = ast.parse(ann.value.strip(), mode="eval").body
                except (SyntaxError, ValueError):
                    continue
            yield ann


def _is_or(node: ast.AST) -> bool:
    return isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr)


def _count_unions(ann: ast.AST) -> int:
    """Count `a | b | c` chains once each. Iterative: generated code nests deeply."""
    n, stack = 0, [(ann, False)]
    while stack:
        node, parent_is_or = stack.pop()
        here = _is_or(node)
        if here and not parent_is_or:
            n += 1
        for child in ast.iter_child_nodes(node):
            stack.append((child, here and (child is node.left or child is node.right)))
    return n


def _count_fstrings(tree: ast.AST) -> int:
    """Outermost f-strings only (a nested f-string is part of its parent)."""
    n, stack = 0, [(tree, False)]
    while stack:
        node, inside = stack.pop()
        here = isinstance(node, ast.JoinedStr)
        if here and not inside:
            n += 1
        stack.extend((child, inside or here) for child in ast.iter_child_nodes(node))
    return n


def _annotated(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    a = fn.args
    params = [*a.posonlyargs, *a.args]
    if params and params[0].arg in ("self", "cls"):
        params = params[1:]
    params += [*a.kwonlyargs, a.vararg, a.kwarg]
    return fn.returns is not None or any(p is not None and p.annotation is not None for p in params)


def count_tree(tree: ast.Module, source: bytes) -> dict[str, int]:
    k = dict.fromkeys(COUNTERS, 0)
    k["loc"] = sum(1 for line in source.splitlines() if line.strip())
    k["fstring_modern"] = _count_fstrings(tree)

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            k["funcs"] += 1
            if _annotated(node):
                k["funcann_modern"] += 1
            elif node.type_comment:
                k["funcann_legacy"] += 1
            if node.args.posonlyargs:
                k["posonly"] += 1
            if isinstance(node, ast.AsyncFunctionDef):
                k["async_def"] += 1
            if getattr(node, "type_params", None):
                k["typeparams_modern"] += 1
        elif isinstance(node, ast.ClassDef):
            if getattr(node, "type_params", None):
                k["typeparams_modern"] += 1
            for d in node.decorator_list:
                target = d.func if isinstance(d, ast.Call) else d
                if _name(target) == "dataclass":
                    k["dataclass"] += 1
        elif isinstance(node, ast.AnnAssign):
            k["varann_modern"] += 1
        elif isinstance(node, ast.Assign) and node.type_comment:
            k["varann_legacy"] += 1
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod) and _is_str(node.left):
            k["fstring_legacy"] += 1
        elif isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Attribute):
                if f.attr == "format" and _is_str(f.value):
                    k["fstring_legacy"] += 1
                elif f.attr in ("removeprefix", "removesuffix"):
                    k["removeprefix"] += 1
                elif (isinstance(f.value, ast.Attribute) and f.value.attr == "path"
                      and isinstance(f.value.value, ast.Name) and f.value.value.id == "os"):
                    k["pathlib_legacy"] += 1
                elif f.attr in _PATH_CTORS and isinstance(f.value, ast.Name) and f.value.id == "pathlib":
                    k["pathlib_modern"] += 1
                elif f.attr == "TypeVar":
                    k["typeparams_legacy"] += 1
            elif isinstance(f, ast.Name):
                if f.id == "super":
                    if not node.args and not node.keywords:
                        k["super_modern"] += 1
                    elif len(node.args) == 2:
                        k["super_legacy"] += 1
                elif f.id in _PATH_CTORS:
                    k["pathlib_modern"] += 1
                elif f.id == "TypeVar":
                    k["typeparams_legacy"] += 1
                elif f.id == "zip" and any(kw.arg == "strict" for kw in node.keywords):
                    k["zip_strict"] += 1
        elif isinstance(node, ast.NamedExpr):
            k["walrus"] += 1
        elif isinstance(node, ast.Match):
            k["match"] += 1
        elif isinstance(node, ast.TryStar):
            k["except_star"] += 1
        elif isinstance(node, ast.TypeAlias):
            k["typeparams_modern"] += 1
        elif isinstance(node, ast.ImportFrom) and node.module == "__future__":
            if any(a.name == "annotations" for a in node.names):
                k["future_annotations"] = 1

    for ann in _annotation_nodes(tree):
        k["union_modern"] += _count_unions(ann)
        for sub in ast.walk(ann):
            if isinstance(sub, ast.Subscript):
                nm = _name(sub.value)
                if nm in ("Optional", "Union"):
                    k["union_legacy"] += 1
                elif nm in _BUILTIN_GENERIC and isinstance(sub.value, ast.Name):
                    k["generics_modern"] += 1
                elif nm in _TYPING_GENERIC:
                    k["generics_legacy"] += 1
    return k


def _fail(reason: str) -> dict:
    return {"parsed": False, "counts": None, "type_comments": False, "reason": reason}


def count_source(source: bytes) -> dict:
    """Parse with type comments; if a stray `# type:` breaks that, parse without them.

    Never raises: a file the interpreter cannot parse (Python 2 syntax, null
    bytes, nesting beyond the C parser's depth limit) is reported with a reason.
    """
    type_comments = True
    try:
        try:
            tree = ast.parse(source, type_comments=True)
        except SyntaxError:
            tree = ast.parse(source)
            type_comments = False
        counts = count_tree(tree, source)
    except SyntaxError:
        return _fail("syntax error under this grammar")
    except ValueError:
        return _fail("null bytes or undecodable source")
    except (RecursionError, MemoryError):
        return _fail("too deeply nested")
    return {"parsed": True, "counts": counts, "type_comments": type_comments, "reason": None}
