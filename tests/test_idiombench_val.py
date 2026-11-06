"""The val cut is the four test suites' cases, unchanged, laid out like /pydocs."""

import json
from collections import Counter

from sim_miner import paths
from sim_miner.idiombench.val_ds import SUITES, examples, manifest, write
from sim_miner.schemas.idiombench import Manifest

SUITE_DIRS = [folder for _, folder, _ in SUITES]


def suite_entries(version):
    return [
        (folder, i, x)
        for folder in SUITE_DIRS
        for i, xs in json.loads((paths.LANGUAGE_DIR / folder / version / "manifest.json").read_text())["idioms"].items()
        for x in xs
    ]


def test_every_suite_case_is_in_the_cut_once():
    pairs = examples("3.12")
    expected = Counter((i, x["kind"]) for _, i, x in suite_entries("3.12"))
    assert Counter((e.idiom_id, e.form.value) for _, e in pairs) == expected
    assert sorted(str(src) for src, _ in pairs) == sorted(
        str(paths.LANGUAGE_DIR / f / "3.12" / x["file"]) for f, _, x in suite_entries("3.12"))


def test_cases_are_renumbered_so_suites_do_not_collide():
    files = [e.file for e in manifest("3.15").examples]
    assert len(files) == len(set(files))
    walrus = sorted(f for f in files if f.startswith("walrus/modern_"))
    assert walrus == [f"walrus/modern_{n:02d}.py" for n in range(1, len(walrus) + 1)]


def test_the_cut_copies_files_byte_for_byte_with_a_manifest(tmp_path):
    folder = write("3.11", out=tmp_path)
    m = Manifest.model_validate_json((folder / "manifest.json").read_text())
    by_file = {e.file: e for e in m.examples}
    for src, e in examples("3.11"):
        assert (folder / e.file).read_bytes() == src.read_bytes() == by_file[e.file].code.encode()
    assert {str(p.relative_to(folder)) for p in folder.rglob("*.py")} == set(by_file)


def test_origin_records_where_a_case_came_from():
    es = [e for _, e in examples("3.15")]
    assert all(e.origin and e.origin_revision for e in es)
    assert {e.license for e in es} == {"MIT", "PSF-2.0"}
    assert all("::" in e.origin for e in es if e.source == "pyupgrade_tests")
    assert all(e.origin.startswith("conformance/tests/") for e in es if e.source == "typing_tests")
