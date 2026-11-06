"""IdiomBench's val cut: cases from independent test suites, per Python release.

    IdiomBench/Python/val/<version>/<idiom_id>/<form>_NN.py    copied from dataset/python/<suite>/<version>/
    IdiomBench/Python/val/<version>/manifest.json              the release's examples, as schemas.idiombench.Manifest

The suites are pyupgrade's, ruff's, the typing conformance suite and CPython's tests, as their
miners placed them: an idiom only from the release that introduced it, a case in every release
where it is valid Python. None of it was shown to the rule writer. The suites number their files
separately, so the cut numbers each idiom's forms again, suite by suite in SUITES' order and in
each suite's own file order; `origin` says where every file came from.

    python -m sim_miner.idiombench.val_ds                  # 3.6 ... 3.15
    python -m sim_miner.idiombench.val_ds --python 3.15
"""

from __future__ import annotations

import argparse
import json
import shutil
from collections import Counter
from pathlib import Path

from sim_miner import paths
from sim_miner.mining.doc_miner import VERSIONS
from sim_miner.schemas.idiombench import Cut, Example, Manifest, Source
from sim_miner.schemas.taxonomy import BY_ID

OUT = paths.REPO / "IdiomBench" / "Python" / "val"

# (source, its folder under dataset/python, its licence)
SUITES = [
    (Source.PYUPGRADE_TESTS, "pyupgrade_tests", "MIT"),
    (Source.RUFF_TESTS, "ruff_tests", "MIT"),
    (Source.TYPING_TESTS, "typing_tests", "PSF-2.0"),
    (Source.CPYTHON_TESTS, "cpython_tests", "PSF-2.0"),
]


def origin(source: Source, suite: dict, x: dict) -> str:
    """Where in the suite a case comes from."""
    if source == Source.PYUPGRADE_TESTS:
        return x["test"]
    if source == Source.TYPING_TESTS:
        return f"{suite['path']}/{x['source']}"
    return x["source"]


def examples(version: str, language_dir: Path = paths.LANGUAGE_DIR) -> list[tuple[Path, Example]]:
    """Every case of every suite at one release, with the file it is copied from."""
    numbered: Counter = Counter()
    out = []
    for source, folder, license_ in SUITES:
        suite = json.loads((language_dir / folder / version / "manifest.json").read_text(encoding="utf-8"))
        for idiom_id in sorted(suite["idioms"]):
            for x in sorted(suite["idioms"][idiom_id], key=lambda x: x["file"]):
                numbered[idiom_id, x["kind"]] += 1
                src = language_dir / folder / version / x["file"]
                out.append((src, Example(
                    cut=Cut.VAL,
                    version=version,
                    idiom_id=idiom_id,
                    pep=str(BY_ID[idiom_id].pep),
                    introduced_in=BY_ID[idiom_id].introduced_in,
                    form=x["kind"],
                    file=f"{idiom_id}/{x['kind']}_{numbered[idiom_id, x['kind']]:02d}.py",
                    code=src.read_text(encoding="utf-8"),
                    source=source,
                    origin=origin(source, suite, x),
                    origin_revision=suite.get("commit") or suite["tag"],
                    license=license_,
                )))
    return out


def manifest(version: str, language_dir: Path = paths.LANGUAGE_DIR) -> Manifest:
    """The val cut at one release."""
    return Manifest(cut=Cut.VAL, version=version, examples=[e for _, e in examples(version, language_dir)])


def write(version: str, out: Path = OUT, language_dir: Path = paths.LANGUAGE_DIR) -> Path:
    """The release's folder, rebuilt from scratch: the example files and manifest.json."""
    pairs = examples(version, language_dir)
    m = Manifest(cut=Cut.VAL, version=version, examples=[e for _, e in pairs])
    folder = out / version
    shutil.rmtree(folder, ignore_errors=True)
    for src, e in pairs:
        dest = folder / e.file
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
    (folder / "manifest.json").write_text(m.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return folder


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--python", nargs="+", default=VERSIONS, choices=VERSIONS)
    for version in ap.parse_args(argv).python:
        folder = write(version)
        m = Manifest.model_validate_json((folder / "manifest.json").read_text(encoding="utf-8"))
        n = Counter(e.form.value for e in m.examples)
        by = Counter(e.source.value for e in m.examples)
        print(f"val {version}: {n['modern']} modern, {n['legacy']} legacy, {n['unchanged']} unchanged "
              f"over {len({e.idiom_id for e in m.examples})} idioms ({dict(by)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
