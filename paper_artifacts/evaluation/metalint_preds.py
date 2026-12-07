"""Run one rule run's legacy rules over MetaLint's PEP benchmark, as MetaLint predictions.

MetaLint (arXiv 2507.11687) asks, for each (file, PEP) row, which lines violate
that PEP, i.e. where the legacy form is. We answer each row with the legacy rules
whose metadata.pep is the row's PEP, applied the way the agent's own evaluation
applies them (rule_tools.saved_rules / matches): the rule, constraints and utils
through ast_grep_py. No version verdict is applied: the benchmark files have no
target version, so every legacy match is a prediction.

Each match becomes one violation listing every line it spans, numbered from 1 as
in the gold. The output has MetaLint's prediction schema (id, source,
model_response, ground_truth, error), one row per test row in order, so their
scorer reads it unchanged.

    python paper_artifacts/evaluation/metalint_preds.py <rules_dir> <out.jsonl>

<rules_dir> is a version snapshot, e.g. paper_artifacts/rules/<run>/3.15.
"""

import json
import sys
import time
from pathlib import Path

import yaml
from ast_grep_py import SgRoot

TEST_FILE = Path("baselines/MetaLint-main/data/pep_benchmark/test_pep_v2.json")


def legacy_rules(rules_dir: Path) -> dict[str, list[tuple[str, dict]]]:
    """PEP number -> [(rule id, ast-grep config)] for every legacy rule."""
    by_pep: dict[str, list[tuple[str, dict]]] = {}
    for f in sorted(rules_dir.glob("*.yml")):
        doc = yaml.safe_load(f.read_text())
        metadata = doc.get("metadata") or {}
        if not metadata.get("legacy_from"):
            continue
        config = {k: doc[k] for k in ("rule", "constraints", "utils") if k in doc}
        by_pep.setdefault(str(metadata.get("pep")), []).append((doc["id"], config))
    return by_pep


def response(pep: str, code: str, rules: list[tuple[str, dict]],
             broken: set[str]) -> tuple[str, list[str]]:
    """The MetaLint-format answer for one row, and the ids of the rules that fired.

    A rule ast-grep cannot load matches nothing and is added to `broken`.
    """
    lines = code.split("\n")
    root = SgRoot(code, "python").root()
    violations, fired = [], []
    for rule_id, config in rules:
        try:
            found = root.find_all(config)
        except Exception:
            broken.add(rule_id)
            continue
        for node in found:
            r = node.range()
            span = range(r.start.line, r.end.line + 1)
            numbered = "\n".join(f"{i + 1:>3} {lines[i]}" for i in span)
            violations.append(json.dumps({"line": numbered, "fix": [], "rule": rule_id}))
            fired.append(rule_id)
    body = "\n".join(violations) if violations else "NO VIOLATIONS FOUND"
    return f"**Idiom {pep} Violations:**\n\n{body}", fired


def main(rules_dir: Path, out: Path) -> None:
    by_pep = legacy_rules(rules_dir)
    rows = json.loads(TEST_FILE.read_text())
    broken: set[str] = set()
    start = time.perf_counter()
    with out.open("w") as f:
        for row in rows:
            text, fired = response(row["pep"], row["code"], by_pep.get(row["pep"], []), broken)
            f.write(json.dumps({
                "id": row["id"],
                "source": row["source"],
                "model_response": text,
                "ground_truth": row["messages"][1]["content"],
                "error": False,
                "rules_fired": fired,
            }) + "\n")
    seconds = time.perf_counter() - start
    covered = sorted(p for p in by_pep if p in {r["pep"] for r in rows})
    print(f"{rules_dir}: {len(rows)} rows in {seconds:.2f}s "
          f"({1000 * seconds / len(rows):.1f} ms/row); legacy rules for PEPs {covered}; "
          f"rules ast-grep could not load: {sorted(broken) or 'none'}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
