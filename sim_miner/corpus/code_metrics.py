"""Per-file metrics — the grain layer 1 hands to detection.

One row per file. Detection enriches each row into code-block rows, so nothing
here may depend on whether an idiom is present; these measure the *opportunity
surface*, not its use.

They earn their place three ways:

  normalisation   "412 uses" means nothing without a denominator. Rates are per
                  1,000 SLOC, not per repo.
  triviality      Allamanis excludes files under 20 identifier+literal tokens
                  and compares on token sets; that count comes from here.
  honesty         a file that does not parse is silently absent from every AST
                  count. Python 2 files under a 3.x parser are the common case,
                  and they cluster in exactly the early history we care about.
"""

from __future__ import annotations

import ast
import io
import keyword
import re
import tokenize
from dataclasses import dataclass


@dataclass(frozen=True)
class LineMetrics:
    loc: int  # every line
    sloc: int  # lines carrying code
    blank_lines: int
    comment_lines: int  # lines that are ONLY a comment
    chars: int


def line_metrics(source: str) -> LineMetrics:
    """Count lines by kind.

    A trailing comment does not make its line a comment line - `return x + 1
    # why` is code. Treating it as a comment understates sloc on well-annotated
    files, which are exactly the mature projects the corpus selects for.
    """
    lines = source.splitlines()
    blank = sum(1 for l in lines if not l.strip())

    comment_only = 0
    try:
        for tok in tokenize.generate_tokens(io.StringIO(source).readline):
            if tok.type == tokenize.COMMENT:
                before = tok.line[: tok.start[1]]
                if not before.strip():
                    comment_only += 1
    except (tokenize.TokenError, IndentationError, SyntaxError):
        # Unparseable files still get line and char counts; the caller records
        # parses=False so the gap is visible rather than silently zero.
        comment_only = sum(1 for l in lines if l.strip().startswith("#"))

    return LineMetrics(
        loc=len(lines),
        sloc=len(lines) - blank - comment_only,
        blank_lines=blank,
        comment_lines=comment_only,
        chars=len(source),
    )


@dataclass(frozen=True)
class AstMetrics:
    """One AST walk, every structural measure.

    Marked (N) are NUMERATOR columns: they measure idiom usage itself, so
    they are recorded for analysis and must never feed a gate or a ranking
    term. `annotated_functions` IS PEP 484 adoption; selecting on it would
    guarantee the study's own result.
    """

    parses: bool
    nodes: int
    functions: int
    classes: int
    # complexity
    max_nesting: int
    cyclomatic: int
    max_function_length: int
    # typing posture
    imports_typing: bool
    imports_typing_extensions: bool  # a backport lets an idiom appear
    # BELOW the declared floor
    annotated_functions: int  # (N)
    total_params: int
    annotated_params: int  # (N)
    # documentation
    docstring_count: int
    has_module_docstring: bool
    # dependency surface
    import_count: int


# A branch point for cyclomatic complexity. One path through a function,
# plus one for each of these.
_BRANCH = (
    ast.If,
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.ExceptHandler,
    ast.With,
    ast.AsyncWith,
    ast.Assert,
    ast.IfExp,
    ast.comprehension,
    ast.Match,
)

_NESTING = (
    ast.If,
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.With,
    ast.AsyncWith,
    ast.Try,
    ast.FunctionDef,
    ast.AsyncFunctionDef,
    ast.ClassDef,
)

_FUNC = (ast.FunctionDef, ast.AsyncFunctionDef)
_DOCSTRINGABLE = _FUNC + (ast.ClassDef, ast.Module)

# Never counted as an unannotated parameter: nobody annotates them, and
# counting them drags every method's annotation rate down.
_IMPLICIT_PARAMS = ("self", "cls")


def _params(node) -> tuple[int, int]:
    """(total, annotated) for one function, ignoring self/cls."""
    a = node.args
    everything = list(a.posonlyargs) + list(a.args) + list(a.kwonlyargs)
    for extra in (a.vararg, a.kwarg):
        if extra is not None:
            everything.append(extra)
    everything = [x for x in everything if x.arg not in _IMPLICIT_PARAMS]
    return len(everything), sum(1 for x in everything if x.annotation is not None)


def ast_metrics(source: str) -> AstMetrics:
    """Structural size and shape. `parses=False` is recorded, never zeroed.

    One iterative walk produces everything. A recursive walk is the obvious
    implementation and it blows the stack on real files.
    """
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError):
        return AstMetrics(False, 0, 0, 0, 0, 0, 0, False, False, 0, 0, 0, 0, False, 0)

    nodes = functions = classes = 0
    branches = imports = docstrings = 0
    annotated_fns = total_params = annotated_params = 0
    deepest = max_fn_len = 0
    imports_typing = imports_typing_ext = False

    stack = [(tree, 0)]
    while stack:
        node, depth = stack.pop()
        nodes += 1

        if isinstance(node, _BRANCH):
            branches += 1
        if isinstance(node, ast.BoolOp):
            branches += len(node.values) - 1  # `a and b and c` is two

        if isinstance(node, (ast.Import, ast.ImportFrom)):
            imports += 1
            names = (
                [a.name for a in node.names]
                if isinstance(node, ast.Import)
                else [node.module or ""]
            )
            for n in names:
                root = n.split(".")[0]
                if root == "typing":
                    imports_typing = True
                elif root == "typing_extensions":
                    imports_typing_ext = True

        if isinstance(node, _DOCSTRINGABLE) and ast.get_docstring(node):
            docstrings += 1

        if isinstance(node, _FUNC):
            functions += 1
            t, a = _params(node)
            total_params += t
            annotated_params += a
            if a or node.returns is not None:
                annotated_fns += 1
            if getattr(node, "end_lineno", None):
                max_fn_len = max(max_fn_len, node.end_lineno - node.lineno + 1)
        elif isinstance(node, ast.ClassDef):
            classes += 1

        child_depth = depth + 1 if isinstance(node, _NESTING) else depth
        deepest = max(deepest, child_depth)
        for child in ast.iter_child_nodes(node):
            stack.append((child, child_depth))

    return AstMetrics(
        parses=True,
        nodes=nodes,
        functions=functions,
        classes=classes,
        max_nesting=deepest,
        cyclomatic=branches + 1,
        max_function_length=max_fn_len,
        imports_typing=imports_typing,
        imports_typing_extensions=imports_typing_ext,
        annotated_functions=annotated_fns,
        total_params=total_params,
        annotated_params=annotated_params,
        docstring_count=docstrings,
        has_module_docstring=bool(ast.get_docstring(tree)),
        import_count=imports,
    )


def identifier_literal_tokens(source: str) -> int:
    """Count identifier and literal tokens — Allamanis's triviality threshold.

    Allamanis (Onward! 2019) excludes files under 20 of these before comparing
    token sets, so trivial files cannot look alike to whatever compares them.
    """
    count = 0
    try:
        for tok in tokenize.generate_tokens(io.StringIO(source).readline):
            if tok.type in (tokenize.NAME, tokenize.NUMBER, tokenize.STRING):
                if tok.type == tokenize.NAME and keyword_like(tok.string):
                    continue
                count += 1
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return count
    return count


def keyword_like(s: str) -> bool:
    return keyword.iskeyword(s) or keyword.issoftkeyword(s)


def future_imports(source: str) -> list[str]:
    """`from __future__ import X` names, which change what the file may use.

    `annotations` makes PEP 604's `X | Y` legal in annotation position years
    before 3.10, so a file carrying it is eligible when its interpreter floor
    alone would say otherwise.
    """
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        m = re.search(r"from\s+__future__\s+import\s+([\w,\s]+)", source)
        return [n.strip() for n in m.group(1).split(",")] if m else []
    out: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module == "__future__":
            out.extend(a.name for a in node.names)
    return out


@dataclass(frozen=True)
class PathKind:
    is_test: bool
    is_vendored: bool
    is_generated: bool


_TEST = re.compile(r"(^|/)(tests?|testing)(/|$)|(^|/)test_[^/]*\.py$|_test\.py$")
_VENDORED = re.compile(
    r"(^|/)(vendor|_vendor|third_party|thirdparty|site-packages|node_modules)(/|$)"
)
_GENERATED = re.compile(
    r"_pb2(_grpc)?\.py$|(^|/)migrations/|(^|/)ui_[^/]*\.py$|\.pb\.py$"
)


def classify_path(path: str) -> PathKind:
    """Mark code that is not the project's own authored source.

    A vendored copy of requests inside another project is that project's
    dependency choice, not its idiom choice; counting it attributes requests'
    style to someone else and counts the same bytes many times over.
    """
    p = path.replace("\\", "/")
    return PathKind(
        bool(_TEST.search(p)), bool(_VENDORED.search(p)), bool(_GENERATED.search(p))
    )
