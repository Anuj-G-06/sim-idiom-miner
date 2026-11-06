"""The publish build: the cuts exactly as built, one flat file per split, and a card that loads them."""

import json

import yaml

from sim_miner.idiombench.publish import build
from sim_miner.idiombench.train_ds import manifest, write
from sim_miner.schemas.idiombench import Example


def test_the_build_holds_the_cut_as_is_plus_its_rows_and_a_card(tmp_path):
    root, out = tmp_path / "IdiomBench", tmp_path / "hf"
    for v in ("3.10", "3.11"):
        write(manifest(v), out=root / "Python" / "train")
    summary = build(root=root, out=out)

    rows = [Example.model_validate_json(l) for l in (out / "Python" / "train.jsonl").read_text().splitlines()]
    expected = len(manifest("3.10").examples) + len(manifest("3.11").examples)
    assert summary == {"train": {"releases": 2, "rows": expected}} and len(rows) == expected
    assert [r.version for r in rows] == sorted((r.version for r in rows), key=lambda v: int(v.split(".")[1]))

    for p in (root / "Python" / "train").rglob("*"):  # every built file, copied unchanged
        if p.is_file():
            assert (out / "Python" / "train" / p.relative_to(root / "Python" / "train")).read_bytes() == p.read_bytes()

    meta = yaml.safe_load((out / "README.md").read_text().split("---")[1])
    assert meta["configs"] == [{"config_name": "python", "data_files": [{"split": "train", "path": "Python/train.jsonl"}]}]
    assert meta["license"] == "cc0-1.0"
