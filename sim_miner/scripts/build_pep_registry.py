"""Build the PEP registry from the official python/peps repository.

    python scripts/build_pep_registry.py            # pull latest, re-pin
    python scripts/build_pep_registry.py --pin SHA  # rebuild at a known SHA

What this writes, `data/pep_registry.json`, IS committed. The 39 MB checkout it
reads is not — see .gitignore. That split is deliberate:

  your peers consume   a single JSON file. No clone, no network, no token, and
                       everyone sees byte-identical data, which is what makes
                       their results comparable.
  we produce           by cloning upstream and re-pinning. The SHA goes in the
                       output, so any published number traces to the exact PEP
                       text behind it.
  the benchmark evolves  by re-running this. A new PEP is a new file upstream;
                       a status change is a diff. `git diff data/pep_registry.json`
                       then shows exactly what moved since the last build.

It is the same pattern as data/python_releases.json: derive, commit, keep the
refresh script. Consistency matters more than cleverness here.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sim_miner.corpus.pep_source import (
    clone_or_update,
    pep_history,
    read_all,
)  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CHECKOUT = ROOT / ".peps-checkout"
OUT = ROOT / "data" / "pep_registry.json"

# The idiom set. History is read only for these: `git log --follow` per PEP is
# a subprocess each, and 744 of them is minutes for data nobody reads.
IDIOMS = [
    8,
    484,
    526,
    544,
    560,
    561,
    589,
    591,
    593,
    604,
    612,
    613,
    646,
    647,
    655,
    673,
    675,
    681,
    688,
    692,
    695,
    696,
    698,
    702,
    705,
    742,
    749,
]

KEEP = (
    "Title",
    "Status",
    "Type",
    "Topic",
    "Created",
    "Python-Version",
    "Post-History",
    "Resolution",
    "Replaces",
    "Superseded-By",
    "Requires",
)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pin", help="rebuild at this upstream SHA instead of latest")
    ap.add_argument(
        "--with-history",
        action="store_true",
        default=True,
        help="read each idiom PEP's own git log (default: on)",
    )
    args = ap.parse_args(argv)

    print("  cloning / updating python/peps ...", flush=True)
    sha = clone_or_update(CHECKOUT, pin=args.pin)
    print("  upstream pinned to %s" % sha)

    headers = read_all(CHECKOUT)
    print("  parsed %d PEPs" % len(headers))

    peps: dict[str, dict] = {}
    for num, h in sorted(headers.items()):
        rec = {k.lower().replace("-", "_"): h[k] for k in KEEP if k in h}
        rec["number"] = num
        peps[str(num)] = rec

    histories: dict[str, list] = {}
    if args.with_history:
        print("  reading git history for %d idiom PEPs ..." % len(IDIOMS), flush=True)
        for num in IDIOMS:
            if num not in headers:
                continue
            rows = pep_history(CHECKOUT, num)
            if not rows:
                continue
            histories[str(num)] = [
                {"date": d, "sha": s, "subject": m} for d, s, m in rows
            ]

    OUT.write_text(
        json.dumps(
            {
                "generated": dt.date.today().isoformat(),
                "upstream": "https://github.com/python/peps",
                "upstream_sha": sha,
                "note": "Derived from the official .rst sources. The checkout itself is "
                "gitignored; this file is the committed artifact. Rebuild with "
                "scripts/build_pep_registry.py.",
                "pep_count": len(peps),
                "history_for": sorted(int(k) for k in histories),
                "peps": peps,
                "history": histories,
            },
            indent=1,
        )
        + "\n",
        encoding="utf-8",
    )

    versioned = sum(1 for r in peps.values() if r.get("python_version"))
    print(
        "  wrote %s  (%d PEPs, %d versioned, history for %d)"
        % (OUT.name, len(peps), versioned, len(histories))
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
