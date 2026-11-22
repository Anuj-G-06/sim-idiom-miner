"""Wild miner: what a file imports, where it uses aliases, and where the idiom rules match.

Every file is parsed once and scanned with three groups of rules:

    rules/import_tracking.yaml   every name an import binds: its module, name and alias
                                 (`from typing import Self`, `from typing import override as ov`, `import typing as t`)
    rules/alias_tracking.yaml    every use of an alias in the code: `S` on line 12 stands for typing's `Self`
    idiom rules                  the rule writer's rules for one release, unchanged

One row per file, facts only:

    {"file", "imports": [{module, name, alias, line}],
             "aliases": [{alias, name, module, line}],
             "matches": [{rule_id, idiom_id, form, line_start, line_end, code}]}

Nothing here links a match to an import. An analysis that needs to, joins them itself: by file
(does it import `Self`, and from typing or typing_extensions?) or by line (is this alias use
already a match?). A match's form is legacy if its rule sets legacy_from, and modern otherwise.

    python -m sim_miner.mining.wild_miner --rules paper_artifacts/rules/<run>/3.15 path/to/repo [...] --out rows.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml
from ast_grep_py import SgNode, SgRoot

RULES = Path(__file__).parent / "rules"
IMPORT_TRACKING = yaml.safe_load((RULES / "import_tracking.yaml").read_text(encoding="utf-8"))["rule"]
ALIAS_TRACKING = yaml.safe_load((RULES / "alias_tracking.yaml").read_text(encoding="utf-8"))["rule"]


def load_rules(folder: Path) -> list[dict]:
    """One release's idiom rules: id, idiom, form (legacy if legacy_from is set) and ast-grep config."""
    rules = []
    for f in sorted(Path(folder).glob("*.yml")):
        doc = yaml.safe_load(f.read_text(encoding="utf-8"))
        meta = doc["metadata"]
        rules.append({
            "rule_id": doc["id"],
            "idiom_id": meta["idiom_id"],
            "form": "legacy" if meta.get("legacy_from") else "modern",
            "config": {k: doc[k] for k in ("rule", "constraints", "utils") if k in doc},
        })
    return rules


def _text(node: SgNode, var: str) -> str | None:
    m = node.get_match(var)
    return m.text() if m else None


def _line(node: SgNode) -> int:
    return node.range().start.line + 1


def imports(root: SgNode) -> list[dict]:
    """Every name the file's imports bind, in source order."""
    out = []
    for n in root.find_all({"rule": IMPORT_TRACKING}):
        future = n.parent() is not None and n.parent().kind() == "future_import_statement"
        out.append({"module": "__future__" if future else _text(n, "MOD"), "name": _text(n, "NAME"),
                    "alias": _text(n, "ALIAS"), "line": _line(n)})
    return out


def aliases(root: SgNode, facts: list[dict]) -> list[dict]:
    """Every use of an alias, with the name it stands for and that name's module, read from the import
    that binds it (the first, when two imports bind the same alias)."""
    bound: dict[str, dict] = {}
    for f in facts:
        if f["alias"]:
            bound.setdefault(f["alias"], f)
    if not bound:
        return []
    return [{"alias": n.text(), "name": bound[n.text()]["name"], "module": bound[n.text()]["module"],
             "line": _line(n)} for n in root.find_all({"rule": ALIAS_TRACKING}) if n.text() in bound]


def matches(root: SgNode, rules: list[dict]) -> list[dict]:
    """Every match of every idiom rule, in source order."""
    out = []
    for r in rules:
        try:
            hits = root.find_all(r["config"])
        except Exception:  # noqa: BLE001  a malformed rule skips itself, not the file
            continue
        out += [{"rule_id": r["rule_id"], "idiom_id": r["idiom_id"], "form": r["form"],
                 "line_start": _line(n), "line_end": n.range().end.line + 1, "code": n.text()} for n in hits]
    return sorted(out, key=lambda m: (m["line_start"], m["rule_id"]))


def mine(source: str, rules: list[dict]) -> dict:
    """One file's imports, alias uses and idiom matches."""
    root = SgRoot(source, "python").root()
    facts = imports(root)
    return {"imports": facts, "aliases": aliases(root, facts), "matches": matches(root, rules)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rules", required=True, type=Path, help="one release's rule folder")
    ap.add_argument("paths", nargs="+", type=Path, help=".py files or folders to scan")
    ap.add_argument("--out", type=Path, help="JSONL, one row per file (default: stdout)")
    a = ap.parse_args(argv)
    rules = load_rules(a.rules)
    out = open(a.out, "w", encoding="utf-8", newline="\n") if a.out else sys.stdout
    try:
        for p in a.paths:
            for f in sorted(p.rglob("*.py")) if p.is_dir() else [p]:
                row = mine(f.read_text(encoding="utf-8", errors="replace"), rules)
                out.write(json.dumps({"file": str(f), **row}) + "\n")
    finally:
        if a.out:
            out.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
