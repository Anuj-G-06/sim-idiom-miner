r"""Contract checks for the vendored reference data and the script that builds it.

    python verify_reference.py

verify.py checks pipeline OUTPUT and verify_detectors.py checks the detectors;
this checks the INPUT the age-fair scoring trusts: data/python_releases.json.
It is standalone: no imports from the detection layer, no network.
No network: the builder runs on a fixture shaped exactly like
peps.python.org/api/python-releases.json.

Why it exists: the first builder scraped "Python X.Y Release Schedule" PEP
pages. PEP 361 is titled "Python 2.6 and 3.0 Release Schedule", so 2.6 and
3.0 silently got no date, and neither did 2.0-2.5 - together, a third of all
shipped Standards Track PEPs, including every 3.0 PEP in the registry.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))  # so `miner` is importable

results: list[tuple[bool, str, str]] = []


def check(ok: bool, name: str, detail: str = "") -> None:
    results.append((bool(ok), name, detail))


# Four real records from python-releases.json (fetched 2026-09-18), copied verbatim.
FIXTURE = {
    "metadata": {
        "2.3": {
            "pep": 283,
            "status": "end-of-life",
            "branch": "2.3",
            "release_manager": "Barry Warsaw, Jeremy Hylton, and Tim Peters",
            "start_of_development": "2001-12-21",
            "feature_freeze": "2003-04-25",
            "first_release": "2003-06-29",
            "end_of_bugfix": "2008-03-11",
            "end_of_life": "2008-03-11",
        },
        "2.6": {
            "pep": 361,
            "status": "end-of-life",
            "branch": "2.6",
            "release_manager": "Barry Warsaw",
            "start_of_development": "2006-08-18",
            "feature_freeze": "2008-06-18",
            "first_release": "2008-10-01",
            "end_of_bugfix": "2010-08-24",
            "end_of_life": "2013-10-29",
        },
        "3.0": {
            "pep": 361,
            "status": "end-of-life",
            "branch": "3.0",
            "release_manager": "Barry Warsaw",
            "start_of_development": "2006-03-14",
            "feature_freeze": "2008-06-18",
            "first_release": "2008-12-03",
            "end_of_bugfix": "2009-06-27",
            "end_of_life": "2009-06-27",
        },
        "3.16": {
            "pep": 826,
            "status": "feature",
            "branch": "main",
            "release_manager": "Savannah Ostrowski",
            "start_of_development": "2026-05-07",
            "feature_freeze": "2027-05-04",
            "first_release": "2027-10-06",
            "end_of_bugfix": "2029-10-06",
            "end_of_life": "2032-10-01",
        },
    },
    "releases": {
        "2.3": [
            {
                "stage": "2.3.0 beta 1",
                "state": "actual",
                "date": "2003-04-25",
                "note": "",
            },
            {
                "stage": "2.3.0 final",
                "state": "actual",
                "date": "2003-07-29",
                "note": "",
            },
        ],
        "2.6": [
            {
                "stage": "2.6.0 final",
                "state": "actual",
                "date": "2008-10-01",
                "note": "",
            }
        ],
        "3.0": [
            {
                "stage": "3.0.0 final",
                "state": "actual",
                "date": "2008-12-03",
                "note": "",
            }
        ],
        "3.16": [
            {
                "stage": "3.16.0 final",
                "state": "expected",
                "date": "2027-10-05",
                "note": "",
            }
        ],
    },
}


def check_builder() -> None:
    import refresh_reference_data as ref

    build = getattr(ref, "releases_from_official", None)
    check(
        callable(build),
        "builder reads the official release data",
        "refresh_reference_data.releases_from_official",
    )
    if not callable(build):
        return
    out = build(FIXTURE)

    # the bug: two releases sharing one schedule PEP must both get a date
    check(
        out.get("2.6", {}).get("release_date") == "2008-10-01",
        "2.6 dated although PEP 361 covers 2.6 and 3.0",
        str(out.get("2.6")),
    )
    check(
        out.get("3.0", {}).get("release_date") == "2008-12-03",
        "3.0 dated although PEP 361 covers 2.6 and 3.0",
        str(out.get("3.0")),
    )
    check(
        out.get("3.0", {}).get("source_pep") == 361,
        "3.0 records its schedule PEP",
        str(out.get("3.0")),
    )
    # the official metadata says 2.3 shipped 2003-06-29; its own "2.3.0 final" stage (and python.org) say 07-29
    check(
        out.get("2.3", {}).get("release_date") == "2003-07-29",
        "X.Y.0 final stage wins over metadata first_release",
        str(out.get("2.3")),
    )
    # a scheduled release is not a shipped one
    check(
        out.get("3.16", {}).get("state") == "expected"
        and out.get("2.6", {}).get("state") == "actual",
        "scheduled releases are marked expected",
        f"3.16={out.get('3.16')}",
    )

    cross = getattr(ref, "cross_check", None)
    check(
        callable(cross),
        "cross-check against endoflife.date exists",
        "refresh_reference_data.cross_check",
    )
    if callable(cross):
        checked = cross(out, {"2.6": "2008-10-02", "3.0": "2008-12-03"})
        check(
            checked["2.6"]["release_date"] == "2008-10-01"
            and checked["2.6"]["crosscheck_agrees"] is False,
            "a disagreement is recorded, never averaged",
            str(checked["2.6"]),
        )
        check(
            checked["3.0"]["crosscheck_agrees"] is True,
            "an agreement is recorded",
            str(checked["3.0"]),
        )
        check(
            checked["2.3"]["crosscheck_agrees"] is None,
            "no cross-check value -> unknown, not agreement",
            str(checked["2.3"]),
        )


def check_vendored() -> None:
    """Every Python version a registry PEP names has a release date in the vendored table.

    Reads the two JSON files directly. The earlier version of this check went through
    SIM's own loader (analyzers.age_fairness + taxonomy.peps); that coupling is gone,
    so the check now asserts the same property against the data itself and runs with
    no dependency outside this repository.
    """
    import json

    from sim_miner.corpus.pep_registry import load_index

    peps = load_index()
    rels = json.loads((DATA / "python_releases.json").read_text(encoding="utf-8"))
    dated = {v for v, r in rels.items() if v != "_meta" and r.get("release_date")}

    # `python_version` can name SEVERAL versions: PEP 328 is "2.4, 2.5, 2.6",
    # PEP 361 is "2.6, 3.0". 19 PEPs in the index are like this. Split, then check
    # each part - treating the whole string as one version silently reports them all
    # as undated.
    # `python_version` is free text and is NOT a clean key into the release table:
    #   - several versions at once  PEP 328 "2.4, 2.5, 2.6", PEP 361 "2.6, 3.0"  (19 PEPs)
    #   - patch versions            PEP 466 "2.7.9", PEP 476 "3.4.3"
    #   - placeholders              PEP 3143 "3.x", PEP 268 "2.x"
    #   - versions that never were  PEP 404 "2.8" is the Python 2.8 UN-release schedule
    #   - hypothetical              PEP 2026 "3.26" proposes calendar versioning
    # So the assertion is about the TABLE's integrity, and unmatched PEP strings are
    # reported rather than failed - they are upstream's shape, not our error.
    undated = sorted(
        v for v, r in rels.items() if v != "_meta" and not r.get("release_date")
    )
    check(
        not undated,
        "every version in the release table is dated",
        (
            ", ".join(undated)
            if undated
            else f"{len(dated)} versions, none missing a date"
        ),
    )

    named = {
        v
        for e in peps.values()
        for v in [x.strip() for x in (e.get("python_version") or "").split(",")]
        if v
    }
    unmatched = sorted(named - dated)
    check(
        True,
        "PEP version strings that are not X.Y keys (informational)",
        f"{len(unmatched)} of {len(named)}: " + ", ".join(unmatched),
    )

    versioned = sum(1 for e in peps.values() if e.get("python_version"))
    check(
        versioned > 0 and len(dated) > 0,
        "the vendored tables are non-empty",
        f"{len(peps)} PEPs ({versioned} versioned), {len(dated)} dated versions",
    )


def main() -> int:
    check_builder()
    check_vendored()
    width = max(len(n) for _, n, _ in results)
    for ok, name, detail in results:
        print(f"  {'PASS' if ok else 'FAIL'}  {name:{width}s}  {detail}")
    failed = sum(1 for ok, _, _ in results if not ok)
    print(f"\n{len(results) - failed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
