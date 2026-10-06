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
    loc: int            # every line
    sloc: int           # lines carrying code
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
    parses: bool
    nodes: int
    functions: int
    classes: int


def ast_metrics(source: str) -> AstMetrics:
    """Structural size. `parses=False` is recorded, never reported as zero.

    `nodes` is the density signal; `functions` and `classes` are denominators
    for the idiom counts detection will add. Most of the idiom set attaches
    to a signature or a class body -- PEP 484, 604, 612, 695 annotations,
    PEP 557 dataclasses -- so "what share of functions carry an annotation"
    is the natural adoption rate, and it needs the function count to exist.

    The walk is iterative. A recursive one is the obvious implementation and
    it blows the stack on real files.
    """
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError):
        return AstMetrics(False, 0, 0, 0)

    nodes = functions = classes = 0
    stack = [tree]
    while stack:
        node = stack.pop()
        nodes += 1
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions += 1
        elif isinstance(node, ast.ClassDef):
            classes += 1
        stack.extend(ast.iter_child_nodes(node))
    return AstMetrics(True, nodes, functions, classes)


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
_VENDORED = re.compile(r"(^|/)(vendor|_vendor|third_party|thirdparty|site-packages|node_modules)(/|$)")
_GENERATED = re.compile(r"_pb2(_grpc)?\.py$|(^|/)migrations/|(^|/)ui_[^/]*\.py$|\.pb\.py$")


def classify_path(path: str) -> PathKind:
    """Mark code that is not the project's own authored source.

    A vendored copy of requests inside another project is that project's
    dependency choice, not its idiom choice; counting it attributes requests'
    style to someone else and counts the same bytes many times over.
    """
    p = path.replace("\\", "/")
    return PathKind(bool(_TEST.search(p)), bool(_VENDORED.search(p)), bool(_GENERATED.search(p)))
