"""MetaLint's blind second annotation (annotator C) as a MetaLint prediction file.

inter-annotator_annotations/ holds annotator C's re-annotation of every file, made
without access to the gold (paper v5, appendix F.4). Each range becomes one
violation listing its lines, in the format metalint_preds.py writes, so the same
scorer reads it.

    python paper_artifacts/evaluation/metalint_human.py <out.jsonl>
"""

import json
import sys
from pathlib import Path

BENCH = Path("baselines/MetaLint-main/data/pep_benchmark")


def main(out: Path) -> None:
    rows = json.loads((BENCH / "test_pep_v2.json").read_text())
    with out.open("w") as f:
        for row in rows:
            lines = row["code"].split("\n")
            path = BENCH / "inter-annotator_annotations" / f"{row['id']}.json"
            violations = []
            if path.exists() and path.read_text().strip():
                for v in json.loads(path.read_text())["violations"]:
                    span = range(v["start_lineno"] - 1, min(v["end_lineno"], len(lines)))
                    numbered = "\n".join(f"{i + 1:>3} {lines[i]}" for i in span)
                    violations.append(json.dumps({"line": numbered, "fix": []}))
            body = "\n".join(violations) if violations else "NO VIOLATIONS FOUND"
            f.write(json.dumps({
                "id": row["id"],
                "source": row["source"],
                "model_response": f"**Idiom {row['pep']} Violations:**\n\n{body}",
                "ground_truth": row["messages"][1]["content"],
                "error": False,
            }) + "\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
