"""Execute every curated example under sim_miner/examples/; all must exit 0.

Also cross-checks the directory against the taxonomy: every minable static
idiom must have a modern.py, and a legacy.py iff the taxonomy defines a legacy
form. (py-typed is exempt: it is a repo-level marker, not expressible as a
script; inlined-comprehensions is exempt: no surface syntax.)

    python -m sim_miner.verify_examples
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from sim_miner.mining.taxonomy import ALL_IDIOMS

EXAMPLES = Path(__file__).resolve().parent / "examples"
NOT_SCRIPTABLE = {"py-typed", "inlined-comprehensions"}


def main() -> int:
    failures: list[str] = []

    files = sorted(EXAMPLES.rglob("*.py"))
    for f in files:
        try:
            proc = subprocess.run([sys.executable, str(f)], capture_output=True,
                                  text=True, timeout=30, stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            failures.append(f"{f.relative_to(EXAMPLES)}: timeout")
            continue
        if proc.returncode != 0:
            last = proc.stderr.strip().splitlines()[-1] if proc.stderr.strip() else "?"
            failures.append(f"{f.relative_to(EXAMPLES)}: {last}")
    print(f"run: {len(files) - len(failures)}/{len(files)} examples exit clean")

    # coverage against the taxonomy (static idioms for now)
    missing: list[str] = []
    for spec in ALL_IDIOMS:
        if spec.kind != "static" or spec.idiom_id in NOT_SCRIPTABLE:
            continue
        d = EXAMPLES / spec.idiom_id
        if not (d / "modern.py").exists():
            missing.append(f"{spec.idiom_id}/modern.py")
        if spec.legacy and not (d / "legacy.py").exists():
            missing.append(f"{spec.idiom_id}/legacy.py")
    if missing:
        print(f"missing vs taxonomy: {', '.join(missing)}")
    else:
        print("coverage: every minable static idiom has its example files")

    for msg in failures:
        print("FAIL", msg)
    return 1 if failures or missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
