"""Run every example under dataset/python/synthetic_tests/ with its version's interpreter; all must run.

Also cross-checks against the taxonomy: at every version, every static idiom
that exists there must have a modern example.

    python -m sim_miner.verify_examples
"""

from __future__ import annotations

from sim_miner import paths
from sim_miner.mining.doc_miner import VERSIONS, interpreter, runs
from sim_miner.schemas.taxonomy import ALL_IDIOMS

EXAMPLES = paths.SYNTHETIC


def main() -> int:
    failures: list[str] = []
    missing: list[str] = []
    total = 0
    for version in VERSIONS:
        python, folder = interpreter(version), EXAMPLES / version
        for f in sorted(folder.rglob("*.py")):
            total += 1
            if not runs(f.read_text(), python):
                failures.append(str(f.relative_to(EXAMPLES)))
        for spec in ALL_IDIOMS:
            exists = not spec.introduced_in or tuple(
                map(int, spec.introduced_in.split("."))
            ) <= tuple(map(int, version.split(".")))
            if spec.kind == "static" and exists:
                if not (folder / spec.idiom_id / "modern_01.py").exists():
                    missing.append(f"{version}/{spec.idiom_id}")
    print(f"run: {total - len(failures)}/{total} examples run")
    print(f"missing a modern example: {', '.join(missing) or 'none'}")
    for msg in failures:
        print("FAIL", msg)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
