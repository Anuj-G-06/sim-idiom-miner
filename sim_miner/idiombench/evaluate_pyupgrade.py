"""Score pyupgrade on an IdiomBench cut: legacy recall and precision, per release.

    python -m sim_miner.idiombench.evaluate_pyupgrade --cut val
    python -m sim_miner.idiombench.evaluate_pyupgrade --cut train --python 3.15 --json scores.json

pyupgrade rewrites code to a newer Python's forms, so it detects legacy forms only. Each release
is scored like evaluate.py's legacy part, over the same examples (evaluate.legacy_pool): an
example counts as flagged if pyupgrade, targeting that release (--py3XX-plus), rewrites it.
pyupgrade does not say which of its fixers made a rewrite, so a rewrite by a fixer unrelated to
the example's idiom counts too. Modern recall and lookalikes do not apply.

The tool is pinned: pyupgrade 3.22.0, on Python 3.15 (it parses with the interpreter it runs on,
so 3.15 syntax needs 3.15), through uvx. One pyupgrade process scores a whole release.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

from sim_miner.idiombench.evaluate import ROOT, legacy_pool, legacy_score, manifests, pct, write_examples
from sim_miner.mining.doc_miner import VERSIONS
from sim_miner.schemas.idiombench import Cut, Manifest

TOOL = ["uvx", "--python", "3.15", "--from", "pyupgrade==3.22.0", "pyupgrade"]


def rewritten(m: Manifest) -> set[int]:
    """ids of the release's legacy-pool examples that pyupgrade rewrites at that release."""
    with tempfile.TemporaryDirectory(prefix="idiombench-pyupgrade-") as tmp:
        files = write_examples(legacy_pool(m), Path(tmp))
        if not files:
            return set()
        subprocess.run([*TOOL, f"--py{m.version.value.replace('.', '')}-plus", *map(str, files)],
                       capture_output=True, text=True)  # exit 1 when it rewrote something
        return {id(e) for f, e in files.items() if f.read_text(encoding="utf-8") != e.code}


def evaluate(cut: Cut, versions: list[str], root: Path = ROOT) -> dict:
    """{version: {"legacy": [found, false alarms, legacy examples]}} for every release of the cut."""
    out = {}
    for v, m in manifests(cut, versions, root).items():
        hit = rewritten(m)
        out[v] = {"legacy": legacy_score(m, lambda e: id(e) in hit)}
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cut", required=True, choices=[c.value for c in Cut])
    ap.add_argument("--python", nargs="+", default=VERSIONS, choices=VERSIONS)
    ap.add_argument("--root", type=Path, default=ROOT, help="the IdiomBench folder")
    ap.add_argument("--json", type=Path, help="also write every score here")
    a = ap.parse_args(argv)
    scores = evaluate(Cut(a.cut), a.python, a.root)
    print("pyupgrade 3.22.0")
    for v, s in scores.items():
        tp, fp, n = s["legacy"]
        print(f"  {v:5} legacy recall {tp}/{n} = {pct(tp, n):>6}, precision {pct(tp, tp + fp):>6} ({fp} false alarms)")
    if a.json:
        a.json.write_text(json.dumps({"tool": " ".join(TOOL), "scores": scores}, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
