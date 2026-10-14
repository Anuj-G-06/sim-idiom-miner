"""Reading a declared Python floor out of CI configuration.

Six of the twenty measured repositories declare `requires-python` nowhere
and carry no version classifiers, so they have no floor and drop out of any
eligibility denominator. CI config is the remaining DECLARATION: a matrix
saying "we test on 3.9 through 3.12" is a support-policy statement, the
same kind of claim as a trove classifier, and reading it does not touch the
code's content.

That distinction is the whole reason this is allowed. Inferring a floor
from SOURCE -- the way `vermin` does, by spotting syntax that needs a given
version -- reads the numerator: "this file uses `match`, so it needs 3.10",
followed by "could this file have used `match`?" Circular, and it would
guarantee the study's own result. A CI matrix is a declaration, not an
observation of the code.

Shapes measured across the corpus before writing this, 71 occurrences:
    python-version: "3.12"                    41   scalar
    python-version: ${{ matrix.python-version }}  16   a reference
    python-version: ["3.7", "3.9", "3.10"]    14   inline list
    travis  python:\\n  - 2.7                   2   block list
    tox     envlist = py38,py39                1   env names

The reference form resolves itself: the literals it points at live in a
`matrix:` block that is itself a `python-version:` key, so scanning every
occurrence and keeping only the literals catches both.
"""

import sys, pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from sim_miner.corpus.ci_config import CI_PATHS, ci_python_versions


def test_a_scalar_version_is_read():
    assert ci_python_versions('      python-version: "3.12"\n') == [(3, 12)]


def test_an_unquoted_scalar_is_read():
    assert ci_python_versions("      python-version: 3.11\n") == [(3, 11)]


def test_an_inline_list_gives_every_version():
    txt = '        python-version: ["3.7", "3.9", "3.10", "3.11"]\n'
    assert ci_python_versions(txt) == [(3, 7), (3, 9), (3, 10), (3, 11)]


def test_a_block_list_gives_every_version():
    txt = (
        "    python-version:\n"
        '      - "3.8"\n'
        '      - "3.9"\n'
        "      - 3.10\n"
        "    steps:\n"
    )
    assert ci_python_versions(txt) == [(3, 8), (3, 9), (3, 10)]


def test_a_matrix_reference_contributes_nothing_by_itself():
    # The literals live in the matrix block, which is its own
    # python-version: key and is picked up there.
    assert (
        ci_python_versions("        python-version: ${{ matrix.python-version }}\n")
        == []
    )


def test_a_workflow_with_both_a_matrix_and_a_reference_reads_the_matrix():
    txt = (
        "    strategy:\n"
        "      matrix:\n"
        '        python-version: ["3.10", "3.11"]\n'
        "    steps:\n"
        "      - uses: actions/setup-python@v5\n"
        "        with:\n"
        "          python-version: ${{ matrix.python-version }}\n"
    )
    assert ci_python_versions(txt) == [(3, 10), (3, 11)]


def test_travis_style_python_keys_are_read():
    txt = (
        "language: python\n"
        "python:\n"
        "  - 2.7\n"
        '  - "3.5"\n'
        "  - 3.6\n"
        "install:\n"
    )
    assert ci_python_versions(txt, travis=True) == [(2, 7), (3, 5), (3, 6)]


def test_tox_envlist_names_are_read():
    assert ci_python_versions("envlist = py38,py39,py310\n", tox=True) == [
        (3, 8),
        (3, 9),
        (3, 10),
    ]


def test_a_tox_envlist_written_as_a_block_is_read():
    txt = "[tox]\nenvlist =\n    py26\n    py27\n    py33\n    coverage\n"
    assert ci_python_versions(txt, tox=True) == [(2, 6), (2, 7), (3, 3)]


def test_a_wildcard_version_is_not_a_version():
    # "3.x" pins nothing, so it cannot establish a floor.
    assert ci_python_versions('        python-version: "3.x"\n') == []


def test_pypy_entries_are_skipped():
    # pypy-3.9 is a different interpreter. Whether its 3.9 counts as a
    # CPython floor is a judgement this layer should not make silently.
    txt = '        python-version: ["3.11", "pypy-3.9", "pypy3.10"]\n'
    assert ci_python_versions(txt) == [(3, 11)]


def test_a_prerelease_entry_is_skipped():
    txt = '        python-version: ["3.12", "3.13-dev", "3.14.0-alpha.1"]\n'
    assert ci_python_versions(txt) == [(3, 12)]


def test_a_file_declaring_nothing_yields_nothing():
    for txt in ("", "name: CI\non: push\n", "        node-version: 18\n"):
        assert ci_python_versions(txt) == [], txt


def test_results_are_sorted_and_deduplicated():
    txt = '        python-version: ["3.11", "3.9", "3.11", "3.10"]\n'
    assert ci_python_versions(txt) == [(3, 9), (3, 10), (3, 11)]


def test_the_scanned_paths_cover_the_real_shapes():
    assert ".travis.yml" in CI_PATHS and "tox.ini" in CI_PATHS
    assert any("workflows" in p for p in CI_PATHS)


def test_travis_matrix_include_entries_are_read():
    # taehoonlee/tensornets. Travis's other shape: instead of a top-level
    # `python:` block list, each matrix entry is its own list item whose key
    # is `python`. Anchoring the pattern at column zero missed all of them
    # and the repository read as having no floor at all.
    txt = (
        "language: python\n"
        "matrix:\n"
        "  include:\n"
        "    - python: 3.6\n"
        "      env: TF=1.15\n"
        "    - python: 3.6\n"
        "      env: TF=2.0\n"
        "    - python: 2.7\n"
        "      env: TF=1.15\n"
    )
    assert ci_python_versions(txt, travis=True) == [(2, 7), (3, 6)]


def test_a_shell_line_mentioning_a_python_version_is_not_a_declaration():
    # The same file carries `if [[ "$TRAVIS_PYTHON_VERSION" == "2.7" ]]` and
    # `conda create ... python=$TRAVIS_PYTHON_VERSION`. Neither declares
    # support for anything.
    txt = (
        "script:\n"
        '  - if [[ "$TRAVIS_PYTHON_VERSION" == "2.7" ]]; then echo x; fi\n'
        "  - conda create -q -n test python=$TRAVIS_PYTHON_VERSION\n"
    )
    assert ci_python_versions(txt, travis=True) == []
