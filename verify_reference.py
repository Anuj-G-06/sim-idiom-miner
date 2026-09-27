r"""Contract checks for the vendored reference data and the script that builds it.

    python verify_reference.py

verify.py checks pipeline OUTPUT and verify_detectors.py checks the detectors;
this checks the INPUT the age-fair scoring trusts: taxonomy/python_releases.json.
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
sys.path.insert(0, str(HERE))

results: list[tuple[bool, str, str]] = []


def check(ok: bool, name: str, detail: str = "") -> None:
    results.append((bool(ok), name, detail))


# Four real records from python-releases.json (fetched 2026-09-18), copied verbatim.
FIXTURE = {
    "metadata": {
        "2.3": {"pep": 283, "status": "end-of-life", "branch": "2.3",
                "release_manager": "Barry Warsaw, Jeremy Hylton, and Tim Peters",
                "start_of_development": "2001-12-21", "feature_freeze": "2003-04-25",
                "first_release": "2003-06-29", "end_of_bugfix": "2008-03-11", "end_of_life": "2008-03-11"},
        "2.6": {"pep": 361, "status": "end-of-life", "branch": "2.6", "release_manager": "Barry Warsaw",
                "start_of_development": "2006-08-18", "feature_freeze": "2008-06-18",
                "first_release": "2008-10-01", "end_of_bugfix": "2010-08-24", "end_of_life": "2013-10-29"},
        "3.0": {"pep": 361, "status": "end-of-life", "branch": "3.0", "release_manager": "Barry Warsaw",
                "start_of_development": "2006-03-14", "feature_freeze": "2008-06-18",
                "first_release": "2008-12-03", "end_of_bugfix": "2009-06-27", "end_of_life": "2009-06-27"},
        "3.16": {"pep": 826, "status": "feature", "branch": "main", "release_manager": "Savannah Ostrowski",
                 "start_of_development": "2026-05-07", "feature_freeze": "2027-05-04",
                 "first_release": "2027-10-06", "end_of_bugfix": "2029-10-06", "end_of_life": "2032-10-01"},
    },
    "releases": {
        "2.3": [{"stage": "2.3.0 beta 1", "state": "actual", "date": "2003-04-25", "note": ""},
                {"stage": "2.3.0 final", "state": "actual", "date": "2003-07-29", "note": ""}],
        "2.6": [{"stage": "2.6.0 final", "state": "actual", "date": "2008-10-01", "note": ""}],
        "3.0": [{"stage": "3.0.0 final", "state": "actual", "date": "2008-12-03", "note": ""}],
        "3.16": [{"stage": "3.16.0 final", "state": "expected", "date": "2027-10-05", "note": ""}],
    },
}


def check_builder() -> None:
    import refresh_reference_data as ref

    build = getattr(ref, "releases_from_official", None)
    check(callable(build), "builder reads the official release data",
          "refresh_reference_data.releases_from_official")
    if not callable(build):
        return
    out = build(FIXTURE)

    # the bug: two releases sharing one schedule PEP must both get a date
    check(out.get("2.6", {}).get("release_date") == "2008-10-01", "2.6 dated although PEP 361 covers 2.6 and 3.0",
          str(out.get("2.6")))
    check(out.get("3.0", {}).get("release_date") == "2008-12-03", "3.0 dated although PEP 361 covers 2.6 and 3.0",
          str(out.get("3.0")))
    check(out.get("3.0", {}).get("source_pep") == 361, "3.0 records its schedule PEP", str(out.get("3.0")))
    # the official metadata says 2.3 shipped 2003-06-29; its own "2.3.0 final" stage (and python.org) say 07-29
    check(out.get("2.3", {}).get("release_date") == "2003-07-29", "X.Y.0 final stage wins over metadata first_release",
          str(out.get("2.3")))
    # a scheduled release is not a shipped one
    check(out.get("3.16", {}).get("state") == "expected" and out.get("2.6", {}).get("state") == "actual",
          "scheduled releases are marked expected", f"3.16={out.get('3.16')}")

    cross = getattr(ref, "cross_check", None)
    check(callable(cross), "cross-check against endoflife.date exists", "refresh_reference_data.cross_check")
    if callable(cross):
        checked = cross(out, {"2.6": "2008-10-02", "3.0": "2008-12-03"})
        check(checked["2.6"]["release_date"] == "2008-10-01" and checked["2.6"]["crosscheck_agrees"] is False,
              "a disagreement is recorded, never averaged", str(checked["2.6"]))
        check(checked["3.0"]["crosscheck_agrees"] is True, "an agreement is recorded", str(checked["3.0"]))
        check(checked["2.3"]["crosscheck_agrees"] is None, "no cross-check value -> unknown, not agreement",
              str(checked["2.3"]))


def check_vendored() -> None:
    """Every Python version a registry PEP depends on has a release date, via the pipeline's own loader."""
    from analyzers import age_fairness as af
    from analyzers import git_history
    from taxonomy.peps import ALL_PEPS

    lookup = af.build_release_lookup(git_history.load_release_dates(HERE / "taxonomy"))
    missing = sorted({(".".join(map(str, p.version_tuple)), p.number) for p in ALL_PEPS
                      if p.version_tuple and not lookup.get(p.version_tuple)})
    check(not missing, "every registry PEP's Python version has a release date",
          ", ".join(f"{v} (PEP {n})" for v, n in missing[:12]) + (" ..." if len(missing) > 12 else ""))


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
