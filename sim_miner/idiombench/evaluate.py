"""Score rule runs on an IdiomBench cut: modern recall, legacy recall and precision, per release.

    python -m sim_miner.idiombench.evaluate --cut val --rules paper_artifacts/rules/<run> [<run> ...]
    python -m sim_miner.idiombench.evaluate --cut train --rules ... --python 3.15 --json scores.json

A rule run is a folder of release folders, <run>/<version>/*.yml, as the rule writer leaves it.
Each release of the cut is scored with the run's rules for that release. A rule is a legacy rule
if its metadata sets legacy_from, and a modern rule otherwise. Scoring is per file: an example is
found if any rule of its idiom and of the matching kind matches anywhere in it.

    modern recall      modern examples found by their idiom's modern rules, over the sources in
                       MODERN_SOURCES; pyupgrade's modern cases are what it rewrites code to, not
                       independent uses of the idiom, so they are left out
    legacy recall      legacy examples found by their idiom's legacy rules, over LEGACY_SOURCES
    legacy precision   of the examples the legacy rules flag, the share that are legacy; the
                       negatives are the modern and unchanged examples, in the same source, of
                       the idioms that have legacy examples there
    lookalikes         unchanged examples that a modern rule of their idiom flags

The cut is a local folder: the repository's IdiomBench/, or a download of the published dataset
(`huggingface-cli download SwashBuckler001/idiombench --repo-type dataset --local-dir IdiomBench`).
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path

import yaml
from ast_grep_py import SgRoot

from sim_miner import paths
from sim_miner.mining.doc_miner import VERSIONS
from sim_miner.schemas.idiombench import Cut, Example, Form, Manifest, Source

ROOT = paths.REPO / "IdiomBench"
MODERN_SOURCES = {Source.PYDOCS, Source.RUFF_TESTS, Source.TYPING_TESTS, Source.CPYTHON_TESTS, Source.VERMIN_TESTS}
LEGACY_SOURCES = {Source.PYDOCS, Source.PYUPGRADE_TESTS}


def load_rules(folder: Path) -> dict[str, dict[str, list[dict]]]:
    """idiom -> {"modern": [...], "legacy": [...]}: the ast-grep configs of one release's rules."""
    out: dict = defaultdict(lambda: {"modern": [], "legacy": []})
    for f in sorted(folder.glob("*.yml")):
        doc = yaml.safe_load(f.read_text(encoding="utf-8"))
        meta = doc["metadata"]
        kind = "legacy" if meta.get("legacy_from") else "modern"
        out[meta["idiom_id"]][kind].append({k: doc[k] for k in ("rule", "constraints", "utils") if k in doc})
    return out


def found(e: Example, configs: list[dict]) -> bool:
    root = SgRoot(e.code, "python").root()
    return any(root.find(c) for c in configs)


def legacy_pool(m: Manifest) -> list[Example]:
    """The examples legacy recall and precision are computed over: in each source of
    LEGACY_SOURCES, every example of an idiom that has legacy examples there."""
    with_legacy = {(e.source, e.idiom_id) for e in m.examples if e.form == Form.LEGACY and e.source in LEGACY_SOURCES}
    return [e for e in m.examples if (e.source, e.idiom_id) in with_legacy]


def legacy_score(m: Manifest, flagged: Callable[[Example], bool]) -> list[int]:
    """[found, false alarms, legacy examples] over legacy_pool(m), for any detector of legacy forms."""
    pool = legacy_pool(m)
    hit = {id(e): flagged(e) for e in pool}
    tp = sum(hit[id(e)] for e in pool if e.form == Form.LEGACY)
    fp = sum(hit[id(e)] for e in pool if e.form != Form.LEGACY)
    return [tp, fp, sum(e.form == Form.LEGACY for e in pool)]


def score(m: Manifest, rules: dict) -> dict:
    """One release of the cut, scored with one run's rules for that release."""
    modern = [e for e in m.examples if e.form == Form.MODERN and e.source in MODERN_SOURCES]
    unchanged = [e for e in m.examples if e.form == Form.UNCHANGED]
    return {
        "modern": [sum(found(e, rules[e.idiom_id]["modern"]) for e in modern), len(modern)],
        "legacy": legacy_score(m, lambda e: found(e, rules[e.idiom_id]["legacy"])),
        "lookalikes": [sum(found(e, rules[e.idiom_id]["modern"]) for e in unchanged), len(unchanged)],
    }


def manifests(cut: Cut, versions: list[str], root: Path = ROOT) -> dict[str, Manifest]:
    """The cut's manifest for each of these releases that it has."""
    cut = Cut(cut)
    out = {}
    for v in versions:
        mf = root / "Python" / cut.value / v / "manifest.json"
        if mf.exists():
            out[v] = Manifest.model_validate_json(mf.read_text(encoding="utf-8"))
    return out


def write_examples(examples: list[Example], folder: Path) -> dict[Path, Example]:
    """Each example as its own file under `folder` (for tools that read files), by the file's path."""
    out = {}
    for i, e in enumerate(examples):
        f = folder / f"{i:05d}.py"
        f.write_text(e.code, encoding="utf-8", newline="")
        out[f.resolve()] = e
    return out


def evaluate(cut: Cut, runs: list[Path], versions: list[str], root: Path = ROOT) -> dict:
    """{run: {version: score}} for every release present in both the cut and the run."""
    ms = manifests(cut, versions, root)
    return {run.name: {v: score(m, load_rules(run / v)) for v, m in ms.items() if (run / v).is_dir()} for run in runs}


def pct(a: int, b: int) -> str:
    return f"{a / b:.1%}" if b else "-"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cut", required=True, choices=[c.value for c in Cut])
    ap.add_argument("--rules", required=True, nargs="+", type=Path, help="rule runs: folders of release folders")
    ap.add_argument("--python", nargs="+", default=VERSIONS, choices=VERSIONS)
    ap.add_argument("--root", type=Path, default=ROOT, help="the IdiomBench folder")
    ap.add_argument("--json", type=Path, help="also write every score here")
    a = ap.parse_args(argv)
    scores = evaluate(Cut(a.cut), a.rules, a.python, a.root)
    for run, by_v in scores.items():
        print(run)
        for v, s in by_v.items():
            (mh, mn), (tp, fp, ln), (lh, lu) = s["modern"], s["legacy"], s["lookalikes"]
            print(f"  {v:5} modern {mh}/{mn} = {pct(mh, mn):>6} | legacy recall {tp}/{ln} = {pct(tp, ln):>6}"
                  f", precision {pct(tp, tp + fp):>6} ({fp} false alarms) | lookalikes flagged {lh}/{lu}")
    if a.json:
        a.json.write_text(json.dumps(scores, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
