"""Publish IdiomBench to the Hugging Face Hub: the cuts exactly as built, plus one flat file per split.

    python -m sim_miner.idiombench.publish build                  # data/processed/idiombench_hf/
    uv run --extra publish python -m sim_miner.idiombench.publish push OWNER/NAME   # created private

`build` stages, from IdiomBench/:

    Python/<cut>/<version>/...    each cut copied as is: example files and manifest.json per release
    Python/<cut>.jsonl            every example of the cut, one row each, for `load_dataset`
    README.md                     the dataset card

Hugging Face loads rows from flat files, not from folders of .py files, so each cut is also
flattened: every release's manifest, in release order. A row is a schemas.idiombench.Example.
The cuts' "train" and "val" are the Hub's "train" and "validation" splits.
"""

from __future__ import annotations

import argparse
import json
import shutil
from collections import Counter
from pathlib import Path

from sim_miner import paths
from sim_miner.mining.doc_miner import VERSIONS
from sim_miner.schemas.idiombench import Cut, Manifest

ROOT = paths.REPO / "IdiomBench"
OUT = paths.PROCESSED / "idiombench_hf"
SPLIT = {Cut.TRAIN: "train", Cut.VAL: "validation"}
REPO_ID = "REPO_ID"  # replaced by the Hub id at push time

FIELDS = [
    ("cut", "train (the PEP examples the rule writer was given) or val (independent test suites)"),
    ("version", "the Python release this example is for"),
    ("idiom_id", "the idiom, as in the project's taxonomy"),
    ("pep", "the PEP that introduced the idiom"),
    ("introduced_in", "the release that introduced the idiom"),
    ("form", "modern (the form the PEP introduces), legacy (a form it replaces) or unchanged (a lookalike)"),
    ("file", "the example's file, <idiom_id>/<form>_NN.py, in Python/<cut>/<version>/"),
    ("code", "the example's code"),
    ("source", "where the example comes from: pydocs or a test suite"),
    ("origin", "where in the source, e.g. pep-0604.rst:52 or a test's id"),
    ("origin_revision", "the source's commit or tag"),
    ("license", "the source's licence"),
]


def manifests(cut: Cut, root: Path = ROOT) -> list[Manifest]:
    """The cut's release manifests, validated, in release order."""
    folder = root / "Python" / cut.value
    return [
        Manifest.model_validate_json((folder / v / "manifest.json").read_text(encoding="utf-8"))
        for v in VERSIONS
        if (folder / v / "manifest.json").exists()
    ]


def card(counts: dict, licenses: set[str]) -> str:
    license_ = next(iter(licenses)).lower() if len(licenses) == 1 else "other"
    configs = "\n".join(f"  - split: {SPLIT[c]}\n    path: Python/{c.value}.jsonl" for c in counts)
    per_release = "\n".join(
        f"| {c.value} | {v} | {n['modern']} | {n['legacy']} | {n['unchanged']} | {n['idioms']} |"
        for c, by_v in counts.items()
        for v, n in by_v.items()
    )
    fields = "\n".join(f"| `{name}` | {desc} |" for name, desc in FIELDS)
    return f"""---
pretty_name: IdiomBench
license: {license_}
language:
- en
tags:
- code
- python
- idioms
- pep
configs:
- config_name: python
  data_files:
{configs}
---

# IdiomBench

Python idioms, the ways of writing code that Python Enhancement Proposals (PEPs) introduce, with
examples per Python release. Each idiom has a modern form (what its PEP introduces) and may have
legacy forms (what it replaces).

    from datasets import load_dataset
    ds = load_dataset("{REPO_ID}", "python")

The cuts are also here as built: `Python/<cut>/<version>/<idiom_id>/<form>_NN.py`, with a
`manifest.json` per release. A release holds an idiom only from the release that introduced it,
and an example in every release where it is valid Python, so a detector can be run on a release
folder directly.

- **train**: code blocks from the idioms' PEPs, labelled modern or legacy.
- **validation**: cases from independent test suites.

## Examples per release

| cut | version | modern | legacy | unchanged | idioms |
|---|---|---|---|---|---|
{per_release}

## Fields

| field | meaning |
|---|---|
{fields}

## Licence

Each row names its source's licence ({", ".join(sorted(licenses))}). PEPs are placed in the public
domain or under the CC0-1.0-Universal license.
"""


def build(root: Path = ROOT, out: Path = OUT) -> dict:
    """Stage the cuts, their flat files and the card in `out`, rebuilt from scratch."""
    shutil.rmtree(out, ignore_errors=True)
    counts: dict = {}
    licenses: set[str] = set()
    for cut in Cut:
        ms = manifests(cut, root)
        if not ms:
            continue
        shutil.copytree(root / "Python" / cut.value, out / "Python" / cut.value)
        counts[cut] = {}
        with open(out / "Python" / f"{cut.value}.jsonl", "w", encoding="utf-8", newline="\n") as fh:
            for m in ms:
                for e in m.examples:
                    fh.write(e.model_dump_json() + "\n")
                    licenses.add(e.license)
                n = Counter(e.form.value for e in m.examples)
                counts[cut][m.version.value] = {
                    "modern": n["modern"], "legacy": n["legacy"], "unchanged": n["unchanged"],
                    "idioms": len({e.idiom_id for e in m.examples}),
                }
    (out / "README.md").write_text(card(counts, licenses), encoding="utf-8", newline="\n")
    return {c.value: {"releases": len(by_v), "rows": sum(sum(n[k] for k in ("modern", "legacy", "unchanged"))
                                                         for n in by_v.values())} for c, by_v in counts.items()}


def push(repo_id: str, out: Path = OUT, public: bool = False) -> None:
    """Create repo_id as a dataset (private unless `public`), if it is not there, and upload the build."""
    from huggingface_hub import HfApi  # noqa: PLC0415  (the `publish` extra)

    readme = out / "README.md"
    readme.write_text(readme.read_text(encoding="utf-8").replace(REPO_ID, repo_id), encoding="utf-8", newline="\n")
    api = HfApi()
    api.create_repo(repo_id, repo_type="dataset", private=not public, exist_ok=True)
    api.upload_folder(folder_path=str(out), repo_id=repo_id, repo_type="dataset", commit_message="IdiomBench")
    print(f"pushed {out} to https://huggingface.co/datasets/{repo_id} ({'public' if public else 'private'})")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build")
    p = sub.add_parser("push")
    p.add_argument("repo_id")
    p.add_argument("--public", action="store_true", help="create the dataset public (default: private)")
    a = ap.parse_args(argv)
    if a.cmd == "build":
        print(json.dumps(build(), indent=1))
    else:
        push(a.repo_id, public=a.public)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
