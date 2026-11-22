"""pyupgrade and ruff scored on an IdiomBench cut, with evaluate.py's legacy definitions."""

import shutil

import pytest

from sim_miner.idiombench import evaluate_pyupgrade, evaluate_ruff
from sim_miner.idiombench.evaluate import legacy_score
from sim_miner.schemas.idiombench import Example, Manifest

pytestmark = pytest.mark.skipif(shutil.which("uvx") is None, reason="the tools run through uvx")


def ex(form, n, code, version="3.10"):
    return Example(cut="val", version=version, idiom_id="fstring", pep="498", introduced_in="3.6", form=form,
                   file=f"fstring/{form}_{n:02d}.py", code=code, source="pyupgrade_tests", origin="t",
                   origin_revision="r", license="MIT")


def cut(version="3.10"):
    return Manifest(cut="val", version=version, examples=[
        ex("legacy", 1, 'x = "%s" % (y,)\n', version),  # both tools flag it
        ex("modern", 1, 'x = f"{y}"\n', version),  # neither does
        ex("unchanged", 1, 'x = "%s" % y\n', version),  # pyupgrade leaves it (y may be a tuple); ruff's UP031 flags it
    ])


def test_pyupgrade_flags_what_it_rewrites():
    m = cut()
    hit = evaluate_pyupgrade.rewritten(m)
    assert legacy_score(m, lambda e: id(e) in hit) == [1, 0, 1]


def test_ruff_flags_what_its_idiom_codes_report():
    m = cut()
    hit = evaluate_ruff.reported(m)
    assert legacy_score(m, lambda e: id(e) in hit) == [1, 1, 1]


def test_ruff_has_no_score_before_3_7(tmp_path):
    folder = tmp_path / "IdiomBench" / "Python" / "val" / "3.6"
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text(cut("3.6").model_dump_json())
    assert evaluate_ruff.evaluate("val", ["3.6"], root=tmp_path / "IdiomBench") == {}
    assert evaluate_pyupgrade.evaluate("val", ["3.6"], root=tmp_path / "IdiomBench") == {"3.6": {"legacy": [1, 0, 1]}}
