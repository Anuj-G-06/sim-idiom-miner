"""AST-based idiom detection.

Detects both the modern and the legacy form of each paired idiom, with exact
line spans. AST is used rather than regex because a parser never fires inside a
string literal or a comment, and it reports true multi-line spans.

Every instance carries a `confidence` grade. Some detections are exact (a
`JoinedStr` node *is* an f-string); others are heuristic (deciding whether a
bare `a | b` is a dict merge or a bitwise-or requires type inference we do not
have). Confidence is surfaced in the workbook so low-confidence rows can be
filtered out rather than silently trusted.
"""

from __future__ import annotations

import ast
import re
from dataclasses import asdict, dataclass
from pathlib import Path

IDIOMATIC = "idiomatic"
LEGACY = "legacy"

HIGH, MEDIUM, LOW = "high", "medium", "low"

# typing aliases superseded by collections.abc (PEP 585)
_TYPING_ABCS = {
    "Callable", "Iterable", "Iterator", "Sequence", "MutableSequence",
    "Mapping", "MutableMapping", "AsyncIterator", "AsyncIterable",
    "Awaitable", "Coroutine", "Generator", "Collection", "Container",
    "Reversible", "Hashable", "Sized",
}
# typing generics superseded by builtins (PEP 585)
_TYPING_GENERICS = {"List", "Dict", "Tuple", "Set", "FrozenSet", "Type", "DefaultDict", "Deque"}
_BUILTIN_GENERICS = {"list", "dict", "tuple", "set", "frozenset", "type"}


@dataclass
class Instance:
    file: str
    line_start: int
    line_end: int
    idiom_id: str
    verdict: str
    confidence: str
    snippet: str

    def to_dict(self) -> dict:
        return asdict(self)


def _name_of(node: ast.AST) -> str:
    """Best-effort dotted name for a Name/Attribute node."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ""


def _raises_directly_in(handler: ast.ExceptHandler):
    """Yield Raise nodes owned by `handler`, not by any nested except handler.

    A nested try/except inside a handler body has its own chaining context; its
    raises belong to the inner handler alone.
    """
    stack = list(handler.body)
    while stack:
        node = stack.pop()
        if isinstance(node, ast.Raise):
            yield node
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ExceptHandler):
                continue  # inner handler owns its own raises
            stack.append(child)


class _Collector(ast.NodeVisitor):
    def __init__(self, path: str, source: str) -> None:
        self.path = path
        self.lines = source.splitlines()
        self.out: list[Instance] = []
        self.annotation_nodes: set[int] = set()
        self._open_calls_in_with: set[int] = set()

    # -- helpers ---------------------------------------------------------
    def _snippet(self, node: ast.AST) -> str:
        start = getattr(node, "lineno", 1)
        end = getattr(node, "end_lineno", start) or start
        text = " ".join(ln.strip() for ln in self.lines[start - 1 : end])
        return text[:300]

    def _add(self, node: ast.AST, idiom_id: str, verdict: str, confidence: str = HIGH) -> None:
        self.out.append(
            Instance(
                file=self.path,
                line_start=getattr(node, "lineno", 0),
                line_end=getattr(node, "end_lineno", getattr(node, "lineno", 0)) or 0,
                idiom_id=idiom_id,
                verdict=verdict,
                confidence=confidence,
                snippet=self._snippet(node),
            )
        )

    # -- pre-pass: mark every node that lives inside an annotation -------
    def mark_annotations(self, tree: ast.AST) -> None:
        for node in ast.walk(tree):
            targets = []
            if isinstance(node, ast.AnnAssign):
                targets.append(node.annotation)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.returns:
                    targets.append(node.returns)
                a = node.args
                for arg in [*a.posonlyargs, *a.args, *a.kwonlyargs, a.vararg, a.kwarg]:
                    if arg is not None and arg.annotation is not None:
                        targets.append(arg.annotation)
            for t in targets:
                for sub in ast.walk(t):
                    self.annotation_nodes.add(id(sub))

    def _in_annotation(self, node: ast.AST) -> bool:
        return id(node) in self.annotation_nodes

    # -- strings ---------------------------------------------------------
    def visit_JoinedStr(self, node: ast.JoinedStr) -> None:
        self._add(node, "string-formatting", IDIOMATIC)
        self.generic_visit(node)

    def visit_BinOp(self, node: ast.BinOp) -> None:
        # "%s" % x  ->  legacy interpolation (PEP 498 supersedes)
        if isinstance(node.op, ast.Mod) and isinstance(node.left, ast.Constant) and isinstance(node.left.value, str):
            self._add(node, "string-formatting", LEGACY)
        # X | Y inside an annotation -> PEP 604 union. Only the OUTERMOST node of
        # a chain is recorded: `A | B | C` nests as BinOp(BinOp(A,B),C) and would
        # otherwise emit N-1 rows, while Union[A,B,C] emits exactly one.
        elif isinstance(node.op, ast.BitOr) and self._in_annotation(node):
            nested = isinstance(node.left, ast.BinOp) and isinstance(node.left.op, ast.BitOr)
            if not nested:
                self._add(node, "union-syntax", IDIOMATIC)
        self.generic_visit(node)

    # -- calls -----------------------------------------------------------
    def visit_Call(self, node: ast.Call) -> None:
        func = node.func
        fname = _name_of(func)

        # "...".format(...) on a string literal -> legacy (high confidence).
        # .format() on a variable is skipped: we cannot prove the receiver is
        # a str without type inference. See limitations.
        if (
            isinstance(func, ast.Attribute)
            and func.attr == "format"
            and isinstance(func.value, ast.Constant)
            and isinstance(func.value.value, str)
        ):
            self._add(node, "string-formatting", LEGACY)

        if fname == "isinstance" and isinstance(func, ast.Name):
            self._add(node, "type-comparison", IDIOMATIC)

        if fname == "zip" and isinstance(func, ast.Name):
            has_strict = any(kw.arg == "strict" for kw in node.keywords)
            self._add(node, "zip-strict", IDIOMATIC if has_strict else LEGACY)

        if isinstance(func, ast.Attribute) and func.attr in {"removeprefix", "removesuffix"}:
            self._add(node, "str-affix-strip", IDIOMATIC)

        # MODERN sides for idioms whose legacy side comes from ruff. Without
        # these the adoption rate would be a structurally-false 0%: ruff emits
        # violations, never correct usages.
        if fname == "Path":
            self._add(node, "pathlib-usage", IDIOMATIC)

        if fname == "suppress":
            self._add(node, "suppress-exception", IDIOMATIC)

        # PEP 3135 zero-argument super(); super(Cls, self) is the legacy form.
        if isinstance(func, ast.Name) and func.id == "super":
            self._add(node, "super-call", IDIOMATIC if not node.args else LEGACY)

        # Timezone-aware construction. The two callees differ: datetime.now(tz)
        # takes the zone positionally, but fromtimestamp(ts) takes the TIMESTAMP
        # first - so a bare positional arg there means NAIVE, not aware.
        if isinstance(func, ast.Attribute) and func.attr in {"now", "fromtimestamp"}:
            has_tz_kw = any(kw.arg in {"tz", "tzinfo"} for kw in node.keywords)
            if func.attr == "now":
                aware = has_tz_kw or bool(node.args)
            else:
                aware = has_tz_kw or len(node.args) >= 2
            if aware:
                self._add(node, "timezone-aware-datetime", IDIOMATIC, MEDIUM)

        # open(p) with no explicit mode is already the default
        if fname == "open" and isinstance(func, ast.Name):
            has_mode = len(node.args) > 1 or any(kw.arg == "mode" for kw in node.keywords)
            if not has_mode:
                self._add(node, "open-modes", IDIOMATIC)

        # list(map(...)) / list(filter(...)) -> comprehension is preferred.
        # Both names must be BARE builtins: `list(executor.map(...))` wraps
        # ThreadPoolExecutor.map, where materialising the futures is correct.
        if (
            isinstance(func, ast.Name)
            and func.id == "list"
            and node.args
            and isinstance(node.args[0], ast.Call)
            and isinstance(node.args[0].func, ast.Name)
            and node.args[0].func.id in {"map", "filter"}
        ):
            self._add(node, "comprehension", LEGACY)

        # open() outside a `with` block
        if fname == "open" and isinstance(func, ast.Name) and id(node) not in self._open_calls_in_with:
            self._add(node, "resource-management", LEGACY, MEDIUM)

        self.generic_visit(node)

    # -- comprehensions --------------------------------------------------
    def visit_ListComp(self, node): self._add(node, "comprehension", IDIOMATIC); self.generic_visit(node)
    def visit_SetComp(self, node): self._add(node, "comprehension", IDIOMATIC); self.generic_visit(node)
    def visit_DictComp(self, node): self._add(node, "comprehension", IDIOMATIC); self.generic_visit(node)

    def visit_GeneratorExp(self, node: ast.GeneratorExp) -> None:
        self._add(node, "generator-expression", IDIOMATIC)
        self.generic_visit(node)

    # -- typing ----------------------------------------------------------
    def visit_Subscript(self, node: ast.Subscript) -> None:
        base = _name_of(node.value)
        if self._in_annotation(node):
            if base in {"Optional", "Union"}:
                self._add(node, "union-syntax", LEGACY)
            elif base in _TYPING_GENERICS:
                self._add(node, "builtin-generics", LEGACY)
            elif base in _BUILTIN_GENERICS:
                self._add(node, "builtin-generics", IDIOMATIC)
        self.generic_visit(node)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        self._add(node, "variable-annotations", IDIOMATIC)
        self.generic_visit(node)

    # -- imports ---------------------------------------------------------
    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        mod = node.module or ""
        if mod == "collections.abc":
            if node.names:
                self._add(node, "abc-imports", IDIOMATIC)
        elif mod == "typing":
            if any(a.name in _TYPING_ABCS for a in node.names):
                self._add(node, "abc-imports", LEGACY)
        elif mod == "__future__":
            if any(a.name == "annotations" for a in node.names):
                self._add(node, "future-annotations", IDIOMATIC)
        self.generic_visit(node)

    # -- exceptions ------------------------------------------------------
    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        if node.type is None:
            self._add(node, "exception-specificity", LEGACY)
        else:
            self._add(node, "exception-specificity", IDIOMATIC)

        # Chaining: only `raise NewError(...)` needs `from`. A bare `raise`
        # re-raises the active exception and already preserves the traceback,
        # so it is idiomatic and must not be counted as legacy.
        #
        # _raises_directly_in stops at nested ExceptHandlers: ast.walk() from an
        # outer handler would descend into inner ones and count their raises
        # twice, once per enclosing handler.
        for sub in _raises_directly_in(node):
            if sub.exc is not None:
                # `except E as e: raise e` re-raises the caught object. There is
                # nothing to chain FROM, and ruff B904 does not flag it either;
                # it belongs to verbose-raise (prefer a bare `raise`).
                rebinds = (isinstance(sub.exc, ast.Name) and node.name and sub.exc.id == node.name)
                if rebinds:
                    self._add(sub, "verbose-raise", LEGACY)
                    continue
                verdict = IDIOMATIC if sub.cause is not None else LEGACY
                self._add(sub, "exception-chaining", verdict)
            else:
                # bare `raise` - the correct way to re-raise (cf. TRY201)
                self._add(sub, "verbose-raise", IDIOMATIC)
        self.generic_visit(node)

    # -- comparisons -----------------------------------------------------
    def visit_Compare(self, node: ast.Compare) -> None:
        for op, comparator in zip(node.ops, node.comparators):
            is_singleton = isinstance(comparator, ast.Constant) and (
                comparator.value is None or comparator.value is True or comparator.value is False
            )
            if isinstance(op, (ast.Eq, ast.NotEq)):
                if is_singleton:
                    self._add(node, "truth-testing", LEGACY)
                if isinstance(node.left, ast.Call) and _name_of(node.left.func) == "type":
                    self._add(node, "type-comparison", LEGACY)
                elif isinstance(comparator, ast.Call) and _name_of(comparator.func) == "type":
                    self._add(node, "type-comparison", LEGACY)
            elif isinstance(op, (ast.Is, ast.IsNot)) and is_singleton:
                self._add(node, "truth-testing", IDIOMATIC)
        self.generic_visit(node)

    # -- control flow ----------------------------------------------------
    def visit_Match(self, node: ast.Match) -> None:
        self._add(node, "pattern-matching", IDIOMATIC)
        self.generic_visit(node)

    def visit_IfExp(self, node: ast.IfExp) -> None:
        self._add(node, "ternary-expression", IDIOMATIC)
        self.generic_visit(node)

    def visit_NamedExpr(self, node: ast.NamedExpr) -> None:
        self._add(node, "walrus", IDIOMATIC)
        self.generic_visit(node)

    # -- with / resource management --------------------------------------
    def visit_With(self, node: ast.With) -> None:
        self._handle_with(node)

    def visit_AsyncWith(self, node: ast.AsyncWith) -> None:
        self._handle_with(node)

    def _handle_with(self, node) -> None:
        self._add(node, "context-manager-stmt", IDIOMATIC)
        # `with a, b:` is the modern counterpart to nesting two with blocks
        if len(node.items) >= 2:
            self._add(node, "nested-with", IDIOMATIC)
        for item in node.items:
            ctx = item.context_expr
            if isinstance(ctx, ast.Call) and _name_of(ctx.func) == "open":
                self._open_calls_in_with.add(id(ctx))
                self._add(ctx, "resource-management", IDIOMATIC)
        self.generic_visit(node)

    # -- functions & classes ---------------------------------------------
    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._handle_func(node, is_async=False)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._handle_func(node, is_async=True)

    def _handle_func(self, node, is_async: bool) -> None:
        if is_async:
            self._add(node, "async-await", IDIOMATIC)
        if node.args.kwonlyargs:
            self._add(node, "kw-only-args", IDIOMATIC)
        if node.args.posonlyargs:
            self._add(node, "pos-only-args", IDIOMATIC)
        self.generic_visit(node)

    def visit_Assign(self, node: ast.Assign) -> None:
        if isinstance(node.value, ast.Lambda):
            self._add(node, "lambda-assignment", LEGACY)
        for t in node.targets:
            if isinstance(t, ast.Name) and t.id == "__slots__":
                # distinct id from the dynamic probe's `slots-adoption`, which
                # counts the same classes at runtime - summing both double-counts
                self._add(node, "slots-declaration", IDIOMATIC)
        self.generic_visit(node)

    def visit_Dict(self, node: ast.Dict) -> None:
        # {**a, **b} -> PEP 584 `a | b`. Checked on EVERY dict literal, not just
        # ones on the right of an assignment: the form also appears in calls,
        # returns and comprehensions.
        if sum(1 for k in node.keys if k is None) >= 2:
            self._add(node, "dict-merge", LEGACY, MEDIUM)
        self.generic_visit(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        for dec in node.decorator_list:
            if "dataclass" in _name_of(dec) or (isinstance(dec, ast.Call) and "dataclass" in _name_of(dec.func)):
                self._add(node, "dataclass", IDIOMATIC)
                break
        for base in node.bases:
            b = _name_of(base)
            if b == "Protocol":
                self._add(node, "protocol", IDIOMATIC)
            elif b == "TypedDict":
                self._add(node, "typed-dict", IDIOMATIC)
            elif b in {"Enum", "IntEnum", "StrEnum", "Flag", "IntFlag"}:
                self._add(node, "enum", IDIOMATIC)
        self.generic_visit(node)

    # -- literals --------------------------------------------------------
    def visit_Constant(self, node: ast.Constant) -> None:
        # PEP 515 grouping underscores. The literal's own source span is read
        # via col_offset - scanning the whole LINE matched identifiers like
        # `num_401_calls`, where "401_" is part of a name, not a number.
        if isinstance(node.value, int) and not isinstance(node.value, bool):
            row = node.lineno - 1
            if 0 <= row < len(self.lines):
                line = self.lines[row]
                start = getattr(node, "col_offset", None)
                end = getattr(node, "end_col_offset", None)
                if (
                    start is not None and end is not None
                    and node.end_lineno == node.lineno
                    and 0 <= start < end <= len(line)
                ):
                    literal = line[start:end]
                    if re.fullmatch(r"[0-9][0-9_]*[0-9]", literal) and "_" in literal:
                        self._add(node, "numeric-underscores", IDIOMATIC)
        self.generic_visit(node)


def analyze_file(path: Path, repo_root: Path) -> tuple[list[Instance], int, str | None]:
    """Return (instances, loc, parse_error)."""
    try:
        source = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return [], 0, f"read: {exc}"

    loc = len(source.splitlines())
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return [], loc, f"syntax: {exc}"

    rel = path.relative_to(repo_root).as_posix()
    collector = _Collector(rel, source)
    collector.mark_annotations(tree)
    collector.visit(tree)
    return collector.out, loc, None


def analyze_tree(repo_root: Path, subdirs: list[str]) -> tuple[list[Instance], list[dict], list[dict]]:
    """Walk `subdirs` under `repo_root`. Returns (instances, file_stats, errors)."""
    instances: list[Instance] = []
    file_stats: list[dict] = []
    errors: list[dict] = []

    for sub in subdirs:
        base = repo_root / sub
        if not base.exists():
            continue
        for path in sorted(base.rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            found, loc, err = analyze_file(path, repo_root)
            rel = path.relative_to(repo_root).as_posix()
            if err:
                errors.append({"file": rel, "error": err})
                continue
            instances.extend(found)
            file_stats.append(
                {
                    "file": rel,
                    "tree": sub,
                    "loc": loc,
                    "idiomatic_n": sum(1 for i in found if i.verdict == IDIOMATIC),
                    "legacy_n": sum(1 for i in found if i.verdict == LEGACY),
                }
            )
    return instances, file_stats, errors
