"""Cohen's kappa of every predictor against MetaLint's two human annotations.

MetaLint's gold (`annotations/`) was written by annotators A and B, who split the
files; annotator C re-annotated every file blind (`inter-annotator_annotations/`,
paper appendix F.4). Their kappa (0.95) turns each annotated range into per-line
binary labels. The released script (scripts/compute_inter_annotator_agreement.py)
pools every line of every file into one kappa; the paper text says per file, then
averaged. Both are computed here, plus kappa on file-level presence.

Any MetaLint-format prediction file can be a predictor; the two annotations are
read from their JSON ranges. Rows are the 536 test rows (file, PEP), restricted to
--peps. A per-file kappa is undefined when both sides label no line or every
line; such a file counts as 1 when the two sides are identical (as here, both
empty), and is otherwise skipped.

Runs in the MetaLint venv (it reuses their response parser and scikit-learn):

    python paper_artifacts/evaluation/metalint_agreement.py [--peps ...] [--json out] preds.jsonl...
"""

import argparse
import json
from pathlib import Path

import numpy as np
from sklearn.metrics import cohen_kappa_score

from metalint_score import ALL_PEPS, METALINT, v4

BENCH = METALINT / "data/pep_benchmark"


def annotation_lines(path: Path, n: int) -> set[int]:
    if not path.exists() or not path.read_text().strip():
        return set()
    lines = set()
    for v in json.loads(path.read_text())["violations"]:
        lines |= set(range(v["start_lineno"], v["end_lineno"] + 1))
    return {i for i in lines if 1 <= i <= n}


def predicted_lines(response: str, n: int) -> set[int]:
    lines = set()
    for violation in v4.load_linter_results(response, pep=True):
        for line in str(violation.get("line", "")).split("\n"):
            try:
                lines.add(int(line.split()[0].strip().removesuffix(":")))
            except (ValueError, IndexError):
                pass
    return {i for i in lines if 1 <= i <= n}


def kappas(a: list[set[int]], b: list[set[int]], sizes: list[int]) -> dict:
    """Pooled line kappa, mean per-file line kappa, file-level kappa."""
    pooled_a, pooled_b, per_file = [], [], []
    for x, y, n in zip(a, b, sizes):
        la = [int(i in x) for i in range(1, n + 1)]
        lb = [int(i in y) for i in range(1, n + 1)]
        pooled_a += la
        pooled_b += lb
        if len(set(la) | set(lb)) > 1:
            per_file.append(cohen_kappa_score(la, lb))
        elif la == lb:
            per_file.append(1.0)
    return {
        "line_pooled": cohen_kappa_score(pooled_a, pooled_b),
        "line_per_file": float(np.mean(per_file)),
        "file": cohen_kappa_score([int(bool(x)) for x in a], [int(bool(y)) for y in b]),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("preds", nargs="*", type=Path)
    parser.add_argument("--peps", default=",".join(ALL_PEPS))
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    peps = set(args.peps.split(","))

    rows = [r for r in json.loads((BENCH / "test_pep_v2.json").read_text()) if r["pep"] in peps]
    sizes = [len(r["code"].split("\n")) for r in rows]
    gold = [annotation_lines(BENCH / "annotations" / f"{r['id']}.json", n) for r, n in zip(rows, sizes)]
    blind = [annotation_lines(BENCH / "inter-annotator_annotations" / f"{r['id']}.json", n)
             for r, n in zip(rows, sizes)]

    out = {"rows": len(rows), "human": kappas(gold, blind, sizes), "preds": {}}
    h = out["human"]
    print(f"{len(rows)} rows. kappa: line pooled | line per file | file")
    print(f"{'annotator C vs gold (A/B)':58} {h['line_pooled']:.3f} | {h['line_per_file']:.3f} | {h['file']:.3f}")
    for path in args.preds:
        preds = {}
        for line in path.open():
            if line.strip():
                rec = json.loads(line)
                preds[rec["id"]] = rec["model_response"]
        pred = [predicted_lines(preds.get(r["id"], ""), n) for r, n in zip(rows, sizes)]
        out["preds"][path.stem] = {"vs_gold": kappas(pred, gold, sizes), "vs_C": kappas(pred, blind, sizes)}
        g, c = out["preds"][path.stem]["vs_gold"], out["preds"][path.stem]["vs_C"]
        print(f"{path.stem[:40]:40} vs gold {g['line_pooled']:.3f} | {g['line_per_file']:.3f} | {g['file']:.3f}"
              f"   vs C {c['line_pooled']:.3f} | {c['line_per_file']:.3f} | {c['file']:.3f}")
    if args.json:
        args.json.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
