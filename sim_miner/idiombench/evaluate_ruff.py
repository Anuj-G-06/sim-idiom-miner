"""Score ruff on an IdiomBench cut: legacy recall and precision, per release.

    python -m sim_miner.idiombench.evaluate_ruff --cut val
    python -m sim_miner.idiombench.evaluate_ruff --cut train --python 3.15 --json scores.json

ruff's rules flag code to modernize, so it detects legacy forms only. Each release is scored like
evaluate.py's legacy part, over the same examples (evaluate.legacy_pool): an example counts as
flagged if ruff, targeting that release, reports one of its idiom's codes in it (CODES; a code is
matched by prefix, so ANN covers ANN001). An idiom with no codes is never flagged. Modern recall
and lookalikes do not apply.

CODES maps each idiom to the ruff rules that flag its legacy form, read from the rules' names and
descriptions; it is ours, not ruff's. The tool is pinned: ruff 0.17.2 through uvx, with preview
rules on and no project configuration. One ruff process scores a whole release. ruff 0.17.2 targets
3.7 at the earliest, so 3.6 gets no score rather than 3.7's.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path

from sim_miner.idiombench.evaluate import ROOT, legacy_pool, legacy_score, manifests, pct, write_examples
from sim_miner.mining.doc_miner import VERSIONS
from sim_miner.schemas.idiombench import Cut, Manifest

TOOL = ["uvx", "ruff@0.17.2", "check", "--isolated", "--preview", "--no-cache", "--exit-zero", "--output-format", "json"]
EARLIEST = (3, 7)  # ruff 0.17.2's lowest --target-version

CODES = {
    "builtin-generics": ["UP006", "UP035"],  # typing.List -> list; deprecated typing imports
    "union-syntax": ["UP007", "UP045"],  # Union[X, Y] -> X | Y; Optional[X] -> X | None
    "typed-dict": ["UP013"],  # functional TypedDict -> class
    "fstring": ["UP031", "UP032"],  # % formatting; .format()
    "variadic-generics": ["UP044"],  # Unpack[Ts] -> *Ts
    "type-param-defaults": ["UP043"],  # default type arguments written out
    "deferred-annotations": ["UP037"],  # quoted annotations
    "str-affix-removal": ["FURB188"],  # slicing after startswith/endswith
    "explicit-encoding": ["PLW1514"],  # open() without encoding
    "type-param-syntax": ["UP040", "UP046", "UP047", "UP049"],  # TypeAlias; Generic[T] classes and functions
    "type-alias": ["PYI026"],  # a type alias without TypeAlias
    "self-type": ["PYI019"],  # a TypeVar bound to the class instead of Self
    "positional-only-params": ["PYI063"],  # __x parameters instead of /
    "type-hints": ["ANN"],  # missing annotations
    "tarfile-filter": ["S202"],  # extractall without filter
}


def reported(m: Manifest) -> set[int]:
    """ids of the release's legacy-pool examples in which ruff reports one of their idiom's codes."""
    with tempfile.TemporaryDirectory(prefix="idiombench-ruff-") as tmp:
        files = write_examples(legacy_pool(m), Path(tmp))
        if not files:
            return set()
        select = ",".join(sorted({c for cs in CODES.values() for c in cs}))
        target = "py" + m.version.value.replace(".", "")
        out = subprocess.run([*TOOL, "--target-version", target, "--select", select, tmp],
                             capture_output=True, text=True, check=True).stdout
        codes = defaultdict(set)
        for d in json.loads(out):
            if d["code"]:  # syntax errors have no code
                codes[Path(d["filename"]).resolve()].add(d["code"])
        return {id(e) for f, e in files.items()
                if any(c.startswith(p) for c in codes[f] for p in CODES.get(e.idiom_id, []))}


def evaluate(cut: Cut, versions: list[str], root: Path = ROOT) -> dict:
    """{version: {"legacy": [found, false alarms, legacy examples]}} for every release of the cut."""
    out = {}
    for v, m in manifests(cut, versions, root).items():
        if tuple(map(int, v.split("."))) < EARLIEST:
            continue
        hit = reported(m)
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
    print("ruff 0.17.2" + ("  (no score at 3.6: ruff targets 3.7 at the earliest)" if "3.6" in a.python else ""))
    for v, s in scores.items():
        tp, fp, n = s["legacy"]
        print(f"  {v:5} legacy recall {tp}/{n} = {pct(tp, n):>6}, precision {pct(tp, tp + fp):>6} ({fp} false alarms)")
    if a.json:
        a.json.write_text(json.dumps({"tool": " ".join(TOOL), "codes": CODES, "scores": scores}, indent=1) + "\n",
                          encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
