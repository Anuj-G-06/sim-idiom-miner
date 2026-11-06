"""IdiomBench's schema: one example is one file at one release, laid out like /pydocs."""

import json

import pytest
from pydantic import ValidationError

from sim_miner import paths
from sim_miner.schemas.idiombench import Cut, Example, Form, Manifest, Source


def make(**over):
    base = dict(
        cut="train",
        version="3.12",
        idiom_id="union-syntax",
        pep="604",
        introduced_in="3.10",
        form="modern",
        file="union-syntax/modern_01.py",
        code="def f(x: int | None) -> str | None: ...\n",
        source="pydocs",
        origin="pep-0604.rst:52",
        origin_revision="44472d0c0acd55c00b9b55a6ba4a6ea381845c2b",
        license="CC0-1.0",
    )
    base.update(over)
    return Example(**base)


def test_an_example_is_one_file_at_one_release():
    e = make()
    assert (e.cut, e.version, e.form, e.source) == (Cut.TRAIN, "3.12", Form.MODERN, Source.PYDOCS)


@pytest.mark.parametrize(
    "over",
    [
        dict(idiom_id="no-such-idiom", file="no-such-idiom/modern_01.py"),  # not in the taxonomy
        dict(pep="484"),  # union-syntax is PEP 604
        dict(introduced_in="3.9"),  # union-syntax came in 3.10
        dict(version="3.9"),  # before the idiom exists
        dict(file="union-syntax/legacy_01.py"),  # the file name says legacy, the form says modern
        dict(file="modern_01.py"),  # not inside the idiom's folder
        dict(source="ruff_tests"),  # train holds only pydocs
        dict(cut="val"),  # val never holds pydocs
        dict(form="unchanged", file="union-syntax/unchanged_01.py"),  # unchanged is val only
        dict(code="  \n"),  # no code
    ],
)
def test_an_inconsistent_example_is_refused(over):
    with pytest.raises(ValidationError):
        make(**over)


def test_a_val_example_comes_from_a_test_suite():
    e = make(cut="val", source="pyupgrade_tests", form="unchanged", file="union-syntax/unchanged_03.py",
             origin="typing_pep604_test.py::test_noop[...]", origin_revision="9c75025", license="MIT")
    assert (e.cut, e.source, e.form) == (Cut.VAL, Source.PYUPGRADE_TESTS, Form.UNCHANGED)


def test_an_idiom_with_two_peps_accepts_either():
    common = dict(idiom_id="pattern-matching", introduced_in="3.10", file="pattern-matching/modern_01.py",
                  code="match x:\n    case _:\n        pass\n")
    assert make(pep="634", **common).pep == "634"
    assert make(pep="636", **common).pep == "636"


def test_a_manifest_holds_one_release_of_one_cut():
    m = Manifest(cut="train", version="3.12", examples=[make(), make(file="union-syntax/modern_02.py")])
    assert len(m.examples) == 2
    with pytest.raises(ValidationError):
        Manifest(cut="train", version="3.13", examples=[make()])  # the example is 3.12
    with pytest.raises(ValidationError):
        Manifest(cut="train", version="3.12", examples=[make(), make()])  # the same file twice


def test_a_pydocs_example_fits_the_schema():
    manifest = json.loads((paths.PYDOCS / "3.12" / "manifest.json").read_text())
    entry = manifest["idioms"]["union-syntax"]["examples"][0]
    e = make(file=entry["file"], form=entry["kind"], origin=entry["source"],
             code=(paths.PYDOCS / "3.12" / entry["file"]).read_text(), origin_revision=manifest["peps"])
    assert e.file == entry["file"]
