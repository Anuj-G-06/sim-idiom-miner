"""Reading the declared interpreter floor out of a packaging manifest.

Python spells this requirement two different ways, in two different files,
and a parser that knows only one of them silently reports "no floor declared"
for every project that uses the other:

    pyproject.toml   [project]          requires-python = ">=3.10"   (PEP 621)
    setup.py         setup(...)         python_requires=">=3.10"     (setuptools)
    setup.cfg        [options]          python_requires = >=3.10     (setuptools)

The 5 Oct 2026 audit found 9 of 20 repositories with no floor at all. At least
one of them, molecularsets/moses, declares `python_requires='>=3.5.0'` in
setup.py and was missed because the pattern only matched `requires-python`.
A missed floor is worse than a wrong one: it reads as "this project declares
nothing", so the repo drops out of the eligibility denominator entirely.
"""

import sys, pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from sim_miner.corpus.measure import declared_requires_python


def test_pep_621_spelling_in_pyproject():
    assert declared_requires_python('requires-python = ">=3.10"') == ">=3.10"


def test_setuptools_spelling_in_setup_py():
    # The one the audit caught. Underscore, and the words the other way round.
    assert declared_requires_python('python_requires=">=3.8.0",') == ">=3.8.0"
    assert declared_requires_python("python_requires='>=3.5.0',") == ">=3.5.0"


def test_setup_cfg_spelling_has_no_quotes():
    assert declared_requires_python("python_requires = >=3.7") == ">=3.7"


def test_the_real_declarations_from_the_audited_corpus():
    # Copied verbatim from the six repos in the 5 Oct 2026 sample that use
    # the setuptools spelling.
    for line, want in [
        ('python_requires=">=3.8,<4.0",', ">=3.8,<4.0"),
        ('python_requires=">=3.8.0",', ">=3.8.0"),
        ("python_requires='>=3.8'", ">=3.8"),
        ('python_requires=">=3.10.0",', ">=3.10.0"),
        ("python_requires='>=3.5.0',", ">=3.5.0"),
        ('python_requires=">=3.10",', ">=3.10"),
    ]:
        assert declared_requires_python(line) == want, line


def test_a_set_expression_survives_intact():
    # requests v2.27.0. The floor module needs the WHOLE spec to resolve this
    # to 3.6; truncating it here would report 2.7.
    spec = ">=2.7, !=3.0.*, !=3.1.*, !=3.2.*, !=3.3.*, !=3.4.*, !=3.5.*"
    assert declared_requires_python('python_requires="%s",' % spec) == spec


def test_a_setup_py_value_wrapped_in_brackets_is_read():
    # giampaolo/pyftpdlib until Feb 2026. The bare branch, meant for setup.cfg,
    # read the opening bracket as the specifier, so the floor fell back to a
    # CI job that tests only 3.13.
    text = 'setup(\n    python_requires=(\n        ">2.7, !=3.0.*, !=3.5.*"\n    ),\n)\n'
    assert declared_requires_python(text) == ">2.7, !=3.0.*, !=3.5.*"
    assert declared_requires_python('python_requires=(">=3.8"),') == ">=3.8"


def test_nothing_declared_returns_none():
    for text in (
        "",
        "name='x'",
        "# python_requires is not set here\n",
        "install_requires=['six']",
    ):
        assert declared_requires_python(text) is None, text


def test_a_commented_out_declaration_is_not_a_declaration():
    assert declared_requires_python("# python_requires='>=3.9'") is None


def test_the_first_declaration_wins_when_a_file_has_several():
    text = 'requires-python = ">=3.9"\npython_requires=">=3.4"'
    assert declared_requires_python(text) == ">=3.9"
