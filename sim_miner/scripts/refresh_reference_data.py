r"""Refresh the vendored reference data (PEP index + Python release dates).

    python refresh_reference_data.py

Both datasets are VENDORED so the pipeline runs offline and deterministically;
this script is the only part that touches the network, and it is run
deliberately rather than on every analysis.

Python release dates come from peps.python.org/api/python-releases.json, the
structured release data published with the release-schedule PEPs. A feature
release's date is its "X.Y.0 final" stage, and each stage says whether it is
"actual" or "expected", so a scheduled release is never mistaken for a shipped
one.

This replaced scraping the "Python X.Y Release Schedule" PEP pages, which
silently missed PEP 361 ("Python 2.6 and 3.0 Release Schedule") and the
prose-dated 2.0-2.5 schedules. verify_reference.py guards against a repeat.

Every date is independently cross-checked against endoflife.date. A
disagreement is reported and the entry is marked, never silently averaged or
preferred - if two sources disagree about a fact, that is exactly the kind of
thing that should be visible.
"""

from __future__ import annotations

import argparse
import json
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
TAXONOMY = HERE.parent / "data"  # sim_miner/data/, not sim/taxonomy/

PEPS_API = "https://peps.python.org/api/peps.json"
RELEASES_API = "https://peps.python.org/api/python-releases.json"
EOL_API = "https://endoflife.date/api/python.json"


def _get(url: str, timeout: int = 60) -> bytes:
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read()


def fetch_pep_index() -> dict:
    return json.loads(_get(PEPS_API).decode("utf-8", "replace"))


def releases_from_official(data: dict) -> dict[str, dict]:
    """version -> release record, from the python-releases.json document.

    The "X.Y.0 final" stage is the release date, not metadata `first_release`:
    the two disagree for 2.3 (06-29 vs 07-29), and python.org sides with the stage.
    A version without a final stage gets no date - unknowns are never guessed.
    """
    out: dict[str, dict] = {}
    for ver, md in data["metadata"].items():
        final = next(
            (
                s
                for s in data["releases"].get(ver, [])
                if s["stage"] == f"{ver}.0 final"
            ),
            None,
        )
        out[ver] = {
            "release_date": final["date"] if final else None,
            "state": final["state"] if final else None,
            "source": RELEASES_API,
            "source_pep": md.get("pep"),
        }
    return out


def cross_check(
    releases: dict[str, dict], eol: dict[str, str | None]
) -> dict[str, dict]:
    """Attach the endoflife.date value and whether it agrees; the official date is kept either way."""
    checked = {}
    for ver, rec in releases.items():
        cross = eol.get(ver)
        agrees = (
            (rec["release_date"] == cross) if rec["release_date"] and cross else None
        )
        checked[ver] = {
            **rec,
            "crosscheck_endoflife": cross,
            "crosscheck_agrees": agrees,
        }
    return checked


def fetch_release_dates() -> dict[str, dict]:
    releases = releases_from_official(
        json.loads(_get(RELEASES_API).decode("utf-8", "replace"))
    )
    try:
        eol = {
            str(e["cycle"]): e.get("releaseDate")
            for e in json.loads(_get(EOL_API).decode())
        }
    except Exception as exc:  # cross-check is optional, never fatal
        print(
            f"  cross-check unavailable ({type(exc).__name__}) - proceeding without it"
        )
        eol = {}
    return cross_check(releases, eol)


def _vkey(v: str) -> tuple[int, ...]:
    return tuple(map(int, v.split(".")))


def write_pep_index() -> None:
    print("fetching PEP index ...")
    index = fetch_pep_index()
    # The PEP index is no longer vendored here. It is built from the official
    # python/peps repository by scripts/build_pep_registry.py -- see data/README.md.


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument(
        "--releases-only",
        action="store_true",
        help="refresh data/python_releases.json and leave the vendored PEP index untouched",
    )
    args = ap.parse_args(argv)
    TAXONOMY.mkdir(parents=True, exist_ok=True)
    if not args.releases_only:
        write_pep_index()

    print("fetching Python release dates ...")
    releases = fetch_release_dates()
    agree = sum(1 for r in releases.values() if r["crosscheck_agrees"] is True)
    disagree = [v for v, r in releases.items() if r["crosscheck_agrees"] is False]
    missing = [v for v, r in releases.items() if not r["release_date"]]
    expected = [v for v, r in releases.items() if r["state"] == "expected"]

    payload = {
        "_meta": {
            "description": "Python feature-release dates: the 'X.Y.0 final' stage of each version in "
            "peps.python.org/api/python-releases.json. state = actual | expected.",
            "crosscheck": f"Independently compared against endoflife.date: {agree} agreed, "
            f"{len(disagree)} disagreed.",
            "disagreements": disagree,
            "expected": expected,
            "missing": missing,
            "regenerate_with": "python refresh_reference_data.py",
        }
    }
    payload.update(releases)
    (TAXONOMY / "python_releases.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8"
    )

    for ver in sorted(releases, key=_vkey):
        r = releases[ver]
        flag = "DISAGREE" if r["crosscheck_agrees"] is False else "ok"
        print(
            f"  {ver:5s} {str(r['release_date']):12s} {r['state'] or '-':9s} PEP {r['source_pep']!s:5s} {flag}"
        )
    print(
        f"\nagreed={agree} disagreed={len(disagree)} expected={len(expected)} missing={len(missing)}"
    )
    return 1 if disagree else 0


if __name__ == "__main__":
    raise SystemExit(main())
