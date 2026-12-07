"""Score MetaLint-format predictions with MetaLint's own PEP-benchmark scorer, on a PEP subset.

Imports idiom_detection_and_localization_v4 from the MetaLint clone and calls its
functions unchanged. The only addition is the PEP set: detection is macro-averaged
over --peps instead of the hardcoded 15, and localization is averaged over the rows
of those PEPs. With all 15 PEPs this reproduces MetaLint's numbers exactly.

Runs in a venv with MetaLint's dependencies (numpy, scikit-learn, fuzzywuzzy, and
what src/datautils imports), not the project venv:

    python paper_artifacts/evaluation/metalint_score.py [--peps 498,616,...] preds.jsonl...

Prints one line per file: detection P R F, localization P R F.
"""

import argparse
import importlib.util
import json
from pathlib import Path

import numpy as np

METALINT = Path(__file__).resolve().parents[2] / "baselines/MetaLint-main"
ALL_PEPS = ["506", "557", "655", "634", "614", "616", "584", "593", "567", "530", "525", "498", "487", "526", "572"]

spec = importlib.util.spec_from_file_location(
    "v4", METALINT / "src/metrics/meta_linting/idiom_detection_and_localization_v4.py")
v4 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v4)


def score(preds_path: Path, peps: list[str]) -> dict:
    rows = [json.loads(line) for line in preds_path.open() if line.strip()]
    rows = [r for r in rows if r["ground_truth"] != ""]
    # per-PEP P/R over all 15 as MetaLint computes them; only the average is restricted
    v4.TEST_SET_IDIOMS = ALL_PEPS
    v4.IDIOMS_ABSENT_FROM_TEST_SET = set()
    precisions, recalls, _, _ = v4.compute_idiom_wise_pr(rows, pep=True)
    p = np.mean([precisions[k] for k in peps]).item()
    r = np.mean([recalls[k] for k in peps]).item()
    loc_rows = [row for row in rows if row["id"].rsplit("_", 1)[1] in peps]
    loc, _, _ = v4.line_level_overlap(loc_rows, pep=True)
    per_pep = {}
    for k in peps:
        pep_loc, _, _ = v4.line_level_overlap([row for row in loc_rows if row["id"].endswith("_" + k)], pep=True)
        per_pep[k] = {"P": precisions[k], "R": recalls[k], "loc_P": pep_loc["P"], "loc_R": pep_loc["R"]}
    return {"det": {"P": p, "R": r, "F": v4.compute_f_score(p, r)}, "loc": loc, "per_pep": per_pep}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("preds", nargs="+", type=Path)
    parser.add_argument("--peps", default=",".join(ALL_PEPS))
    parser.add_argument("--json", type=Path, help="also write every score here")
    args = parser.parse_args()
    peps = args.peps.split(",")
    out = {}
    for path in args.preds:
        s = out[path.stem] = score(path, peps)
        d, l = s["det"], s["loc"]
        print(f"{path.stem:60} det P={d['P']:.4f} R={d['R']:.4f} F={d['F']:.4f} | "
              f"loc P={l['P']:.4f} R={l['R']:.4f} F={l['F']:.4f}")
    if args.json:
        args.json.write_text(json.dumps(out, indent=1))
