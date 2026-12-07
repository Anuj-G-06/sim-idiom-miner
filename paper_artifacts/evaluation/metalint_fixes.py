"""Our rules on MetaLint's human-written fixes: legacy `before`, modern `after`.

Every gold violation in MetaLint's PEP benchmark comes with fixes written by its
annotators. A fix's `before` is the legacy code and its `after` the same code in
the PEP's modern form, so the pairs test both kinds of rule on human-written code:
the modern rules of the PEP should match `after`, its legacy rules should match
`before`, and neither should match the other side.

Fragments are dedented; a fix stored with literal "\\n" is unescaped. Rules are
applied as in metalint_preds.py. Pairs whose two sides are equal, or one side is
empty, are skipped.

    python paper_artifacts/evaluation/metalint_fixes.py <out.json> <rules_dir>...

Prints, per run and PEP, how many pairs each kind of rule gets right.
"""

import json
import sys
import textwrap
from pathlib import Path

import yaml
from ast_grep_py import SgRoot

BENCH = Path("baselines/MetaLint-main/data/pep_benchmark")


def rules_by_pep(rules_dir: Path) -> dict[str, dict[str, list[dict]]]:
    """PEP -> {"modern": [config], "legacy": [config]}."""
    out: dict[str, dict[str, list[dict]]] = {}
    for f in sorted(rules_dir.glob("*.yml")):
        doc = yaml.safe_load(f.read_text())
        metadata = doc.get("metadata") or {}
        kind = "legacy" if metadata.get("legacy_from") else "modern"
        config = {k: doc[k] for k in ("rule", "constraints", "utils") if k in doc}
        out.setdefault(str(metadata.get("pep")), {"modern": [], "legacy": []})[kind].append(config)
    return out


def clean(code: str) -> str:
    if "\n" not in code and "\\n" in code:
        code = code.replace("\\n", "\n")
    return textwrap.dedent(code)


def fires(code: str, configs: list[dict]) -> bool:
    root = SgRoot(code, "python").root()
    for config in configs:
        try:
            if root.find(config):
                return True
        except Exception:
            pass
    return False


def pairs() -> list[tuple[str, str, str]]:
    """(pep, before, after) for every fix of every gold violation in the test rows."""
    rows = json.loads((BENCH / "test_pep_v2.json").read_text())
    out = []
    for row in rows:
        for v in json.loads((BENCH / "annotations" / f"{row['id']}.json").read_text())["violations"]:
            for fix in v.get("fix") or []:
                before, after = clean(fix.get("before") or ""), clean(fix.get("after") or "")
                if before.strip() and after.strip() and before.strip() != after.strip():
                    out.append((row["pep"], before, after))
    return out


def main(out: Path, rules_dirs: list[Path]) -> None:
    all_pairs = pairs()
    result = {}
    for rules_dir in rules_dirs:
        run = rules_dir.parent.name
        by_pep = rules_by_pep(rules_dir)
        counts: dict[str, dict[str, int]] = {}
        for pep, before, after in all_pairs:
            rules = by_pep.get(pep, {"modern": [], "legacy": []})
            c = counts.setdefault(pep, {"pairs": 0, "has_modern": int(bool(rules["modern"])),
                                        "has_legacy": int(bool(rules["legacy"])),
                                        "modern_after": 0, "modern_before": 0,
                                        "legacy_before": 0, "legacy_after": 0})
            c["pairs"] += 1
            c["modern_after"] += fires(after, rules["modern"])
            c["modern_before"] += fires(before, rules["modern"])
            c["legacy_before"] += fires(before, rules["legacy"])
            c["legacy_after"] += fires(after, rules["legacy"])
        result[run] = counts
        print(run)
        for pep, c in sorted(counts.items()):
            print(f"  {pep}: {c['pairs']:3} pairs | modern on after {c['modern_after']:3}, on before "
                  f"{c['modern_before']:3} | legacy on before {c['legacy_before']:3}, on after {c['legacy_after']:3}")
    out.write_text(json.dumps({"pairs": len(all_pairs), "runs": result}, indent=1))


if __name__ == "__main__":
    main(Path(sys.argv[1]), [Path(p) for p in sys.argv[2:]])
