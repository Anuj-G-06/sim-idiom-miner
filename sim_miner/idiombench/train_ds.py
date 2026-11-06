"""IdiomBench's train cut: the pydocs examples the rule writer was given, per Python release.

    IdiomBench/Python/train/<version>/<idiom_id>/<form>_NN.py    copied from dataset/python/pydocs/<version>/
    IdiomBench/Python/train/<version>/manifest.json              the release's examples, as schemas.idiombench.Manifest

Every modern and legacy example in pydocs at a release, byte for byte and under the same file
name, so the agent's rules run on the cut as they ran on /pydocs. The PEP texts and Python's
docs stay in pydocs: the cut holds examples only. PEPs are "placed in the public domain or
under the CC0-1.0-Universal license".

    python -m sim_miner.idiombench.train_ds                  # 3.6 ... 3.15
    python -m sim_miner.idiombench.train_ds --python 3.15
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from sim_miner import paths
from sim_miner.mining.doc_miner import VERSIONS
from sim_miner.schemas.idiombench import Cut, Example, Manifest, Source
from sim_miner.schemas.taxonomy import BY_ID

OUT = paths.REPO / "IdiomBench" / "Python" / "train"
LICENSE = "CC0-1.0"


def manifest(version: str, pydocs: Path = paths.PYDOCS) -> Manifest:
    """The train cut at one release: every example in pydocs' manifest for it."""
    src = json.loads((pydocs / version / "manifest.json").read_text(encoding="utf-8"))
    examples = []
    for idiom_id, entry in src["idioms"].items():
        for x in entry["examples"]:
            examples.append(
                Example(
                    cut=Cut.TRAIN,
                    version=version,
                    idiom_id=idiom_id,
                    pep=str(entry["pep"]),
                    introduced_in=BY_ID[idiom_id].introduced_in,
                    form=x["kind"],
                    file=x["file"],
                    code=(pydocs / version / x["file"]).read_text(encoding="utf-8"),
                    source=Source.PYDOCS,
                    origin=x["source"],
                    origin_revision=src["peps"],
                    license=LICENSE,
                )
            )
    return Manifest(cut=Cut.TRAIN, version=version, examples=examples)


def write(m: Manifest, out: Path = OUT, pydocs: Path = paths.PYDOCS) -> Path:
    """The release's folder, rebuilt from scratch: the example files and manifest.json."""
    folder = out / m.version
    shutil.rmtree(folder, ignore_errors=True)
    for e in m.examples:
        dest = folder / e.file
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(pydocs / m.version / e.file, dest)
    (folder / "manifest.json").write_text(m.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return folder


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--python", nargs="+", default=VERSIONS, choices=VERSIONS)
    for version in ap.parse_args(argv).python:
        m = manifest(version)
        write(m)
        modern = sum(e.form == "modern" for e in m.examples)
        legacy = len(m.examples) - modern
        idioms = len({e.idiom_id for e in m.examples})
        print(f"train {version}: {modern} modern and {legacy} legacy examples over {idioms} idioms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
