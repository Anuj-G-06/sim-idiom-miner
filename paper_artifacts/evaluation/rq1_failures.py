"""Where the rules fail on IdiomBench val: misses and false alarms per idiom, with a cause per miss.

    python paper_artifacts/evaluation/rq1_failures.py <manifest.json> <out.json> <run>...

<run> is a rule run folder (release folders inside); the manifest's release is used.
The cases are those of ../sim's idiombench/report.py (`ours`), scored the same way: an
example is flagged if a rule of its idiom and kind matches anywhere in it.

    modern   positives: modern examples of the modern sources (not pyupgrade's);
             negatives: legacy and unchanged examples of idioms with modern positives,
             except pyupgrade's examples of typed-dict and variadic-generics
    legacy   in each legacy source (pydocs, pyupgrade's tests), every example of an idiom
             that has legacy examples there; positives are the legacy ones

Each missed positive gets one cause, in this order:

    no rule      the run has no rule of that kind for the idiom
    unparsed     tree-sitter's parse of the example contains an ERROR node (grammar lag)
    no match     a rule exists and the file parses, but no rule matches

Totals per run are printed so they can be checked against the report.
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

import yaml
from ast_grep_py import SgRoot

MODERN_SOURCES = {"pydocs", "ruff_tests", "typing_tests", "cpython_tests", "vermin_tests"}
LEGACY_SOURCES = {"pydocs", "pyupgrade_tests"}
SPELLINGS = {"typed-dict", "variadic-generics"}


def load_rules(folder: Path) -> dict[str, dict[str, list[dict]]]:
    out: dict = defaultdict(lambda: {"modern": [], "legacy": []})
    for f in sorted(folder.glob("*.yml")):
        doc = yaml.safe_load(f.read_text())
        metadata = doc.get("metadata") or {}
        kind = "legacy" if metadata.get("legacy_from") else "modern"
        out[metadata.get("idiom_id")][kind].append({k: doc[k] for k in ("rule", "constraints", "utils") if k in doc})
    return out


def cases(examples: list[dict]) -> dict[str, tuple[list[dict], list[dict]]]:
    """kind -> (positives, negatives), as report.py's `ours`."""
    pos_m = [e for e in examples if e["form"] == "modern" and e["source"] in MODERN_SOURCES]
    have = {e["idiom_id"] for e in pos_m}
    neg_m = [e for e in examples if e["form"] != "modern" and e["idiom_id"] in have
             and not (e["source"] == "pyupgrade_tests" and e["idiom_id"] in SPELLINGS)]
    with_legacy = {(e["source"], e["idiom_id"]) for e in examples
                   if e["form"] == "legacy" and e["source"] in LEGACY_SOURCES}
    pool = [e for e in examples if (e["source"], e["idiom_id"]) in with_legacy]
    return {"modern": (pos_m, neg_m),
            "legacy": ([e for e in pool if e["form"] == "legacy"], [e for e in pool if e["form"] != "legacy"])}


def main(manifest: Path, out: Path, runs: list[Path]) -> None:
    m = json.loads(manifest.read_text())
    version, examples = m["version"], m["examples"]
    roots = {e["file"]: SgRoot(e["code"], "python").root() for e in examples}
    unparsed = {f for f, root in roots.items() if root.find(kind="ERROR")}
    pools = cases(examples)
    result = {"version": version, "unparsed_examples": len(unparsed), "runs": {}}
    for run in runs:
        rules = load_rules(run / version)
        per_idiom: dict = defaultdict(lambda: defaultdict(int))
        totals = {}
        for kind, (pos, neg) in pools.items():
            tp = fp = 0
            for e in pos:
                d = per_idiom[e["idiom_id"]]
                d[f"{kind}_pos"] += 1
                configs = rules[e["idiom_id"]][kind]
                if any(roots[e["file"]].find(c) for c in configs):
                    tp += 1
                    d[f"{kind}_found"] += 1
                elif not configs:
                    d[f"{kind}_miss_no_rule"] += 1
                elif e["file"] in unparsed:
                    d[f"{kind}_miss_unparsed"] += 1
                else:
                    d[f"{kind}_miss_no_match"] += 1
            for e in neg:
                d = per_idiom[e["idiom_id"]]
                d[f"{kind}_neg"] += 1
                if any(roots[e["file"]].find(c) for c in rules[e["idiom_id"]][kind]):
                    fp += 1
                    d[f"{kind}_false_alarm"] += 1
            totals[kind] = {"tp": tp, "fp": fp, "pos": len(pos), "neg": len(neg)}
        result["runs"][run.name] = {"totals": totals, "idioms": {k: dict(v) for k, v in per_idiom.items()}}
        t = totals
        print(f"{run.name:40} modern {t['modern']['tp']}/{t['modern']['pos']} fp {t['modern']['fp']} | "
              f"legacy {t['legacy']['tp']}/{t['legacy']['pos']} fp {t['legacy']['fp']}")
    out.write_text(json.dumps(result, indent=1))
    print(f"{len(unparsed)} of {len(examples)} examples have a tree-sitter ERROR node")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), [Path(p) for p in sys.argv[3:]])
