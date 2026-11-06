"""The train cut is pydocs' examples, unchanged and laid out as the rule writer saw them."""

import json

from sim_miner import paths
from sim_miner.idiombench.train_ds import manifest, write
from sim_miner.schemas.idiombench import Manifest


def test_every_pydocs_example_is_in_the_cut_and_nothing_else():
    src = json.loads((paths.PYDOCS / "3.12" / "manifest.json").read_text())
    expected = {x["file"] for e in src["idioms"].values() for x in e["examples"]}
    assert {e.file for e in manifest("3.12").examples} == expected


def test_the_cut_copies_files_byte_for_byte_with_a_manifest(tmp_path):
    folder = write(manifest("3.10"), out=tmp_path)
    m = Manifest.model_validate_json((folder / "manifest.json").read_text())
    assert m.examples
    for e in m.examples:
        assert (folder / e.file).read_bytes() == (paths.PYDOCS / "3.10" / e.file).read_bytes()
    written = {str(p.relative_to(folder)) for p in folder.rglob("*.py")}
    assert written == {e.file for e in m.examples}  # no PEP texts or docs, only examples


def test_an_idiom_appears_only_from_its_release():
    assert "union-syntax" not in {e.idiom_id for e in manifest("3.9").examples}
    assert "union-syntax" in {e.idiom_id for e in manifest("3.10").examples}
