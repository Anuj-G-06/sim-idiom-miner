"""Per-file metrics — the grain layer 1 hands to detection.

One row per file. Detection enriches each row into code-block rows, so every
column here must be computable WITHOUT knowing whether an idiom is present.
"""

import sys, pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from sim_miner.corpus.code_metrics import line_metrics

SRC = '''\
"""Module docstring."""
import os

# a standalone comment
def f(x):
    return x + 1  # trailing comment

'''


def test_counts_lines_by_kind():
    m = line_metrics(SRC)
    # 1 docstring, 2 import, 3 blank, 4 comment, 5 def, 6 return, 7 blank
    assert m.loc == 7
    assert m.blank_lines == 2
    assert m.comment_lines == 1  # the standalone one only
    assert m.sloc == 4  # docstring, import, def, return


def test_a_trailing_comment_does_not_make_the_line_a_comment_line():
    # `return x + 1  # trailing` is code that happens to carry a comment.
    # Counting it as a comment would understate sloc on heavily annotated files.
    m = line_metrics(SRC)
    assert m.comment_lines == 1


def test_chars_counts_the_whole_file():
    assert line_metrics("abc\ndef\n").chars == 8


from sim_miner.corpus.code_metrics import (
    ast_metrics,
    identifier_literal_tokens,
    future_imports,
    classify_path,
)

NESTED = """\
from __future__ import annotations

class A:
    def m(self):
        if True:
            for i in range(3):
                while i:
                    pass

def g(): pass
"""


def test_counts_functions_and_classes():
    m = ast_metrics(NESTED)
    assert m.parses
    assert m.classes == 1
    assert m.functions == 2


def test_a_deeply_nested_file_does_not_blow_the_stack():
    # A recursive AST walk blew the stack on real code during the PEP
    # analysis, which is why the walk is iterative. Depth itself is no
    # longer reported: no idiom-adoption rate uses nesting as a denominator.
    assert ast_metrics(NESTED).parses


def test_a_file_that_does_not_parse_says_so_instead_of_reporting_zero():
    # Python 2 under a 3.x parser. These cluster in exactly the early history
    # the study cares about, so a silent zero would bias the oldest cohort.
    m = ast_metrics("print 'hello'\n")
    assert not m.parses
    assert m.functions == 0


def test_identifier_and_literal_tokens_drive_the_triviality_threshold():
    # Allamanis excludes files under 20 identifier+literal tokens.
    assert identifier_literal_tokens("x = 1\ny = 'two'\n") == 4  # x, 1, y, 'two'


def test_future_imports_are_captured_because_they_change_eligibility():
    assert future_imports(NESTED) == ["annotations"]
    assert future_imports("import os\n") == []


def test_path_classification_marks_what_is_not_the_project_s_own_code():
    assert classify_path("tests/test_foo.py").is_test
    assert classify_path("src/_vendor/requests/api.py").is_vendored
    assert classify_path("proto/thing_pb2.py").is_generated
    own = classify_path("src/pkg/core.py")
    assert not (own.is_test or own.is_vendored or own.is_generated)
