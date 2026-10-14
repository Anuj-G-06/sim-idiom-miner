"""Build the idiom mining schedule from verified PEP and release data.

Reads `data/pep_registry.json` (744 PEPs, from the official python/peps repo) and
`data/python_releases.json` (26 versions, cross-checked) and emits the
per-idiom mining window: release date minus one year to release date plus one.

Nothing is typed by hand. If a PEP's version is wrong here, it is wrong in the
source data and should be fixed there.

    uv run --with pyyaml python scripts/build_idiom_schedule.py
"""

from __future__ import annotations

import datetime as dt
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from sim_miner.corpus.pep_registry import load_index  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"  # was sim/taxonomy/ - see data/README.md
OUT_JSON = ROOT.parent / "data" / "external" / "idiom-schedule.json"
OUT_MD = ROOT.parent / "docs" / "idiom-schedule.md"

WINDOW_YEARS = 1

# The set under study, as supplied 2026-09-26, plus typing PEPs we flag as
# candidate additions. `wave` is the planned order: 1 = first five, 2 = next
# five, 0 = not yet scheduled, None = proposed addition (not in the supplied set).
SUPPLIED = {
    8: 0,
    484: 1,
    526: 1,
    544: 0,
    560: 0,
    561: 0,
    589: 0,
    591: 0,
    593: 0,
    604: 1,
    612: 0,
    613: 0,
    646: 0,
    647: 0,
    655: 0,
    673: 1,
    675: 0,
    681: 0,
    688: 0,
    692: 0,
    695: 1,
    696: 0,
    698: 0,
    702: 0,
    705: 0,
    742: 0,
    749: 0,
}
PROPOSED_ADDITIONS = {
    585: "the most-used typing modernisation of all (List[int] -> list[int]); SIM already detects it",
    563: "`from __future__ import annotations` - the anticipation mechanism itself. Status is Superseded (by PEP 649), which makes it a rare case of an idiom that was standard and then un-recommended",
    586: "Literal types; completes the 3.8 typing cohort",
    649: "your table lists PEP 749 (which implements it) but not 649 itself",
    3107: "function annotations, Python 3.0 (2008) - the origin of the whole line. Needed for any long-run trend",
}

# As the source table typed them, to surface transcription errors.
AS_SUPPLIED_VERSION = {
    484: "3.5",
    526: "3.6",
    544: "3.8",
    560: "3.7",
    561: "3.7",
    589: "3.8",
    591: "3.8",
    593: "3.9",
    604: "3.1",
    612: "3.1",
    613: "3.1",
    646: "3.11",
    647: "3.1",
    655: "3.11",
    673: "3.11",
    675: "3.11",
    681: "3.11",
    688: "3.12",
    692: "3.12",
    695: "3.12",
    696: "3.13",
    698: "3.12",
    702: "3.13",
    705: "3.13",
    742: "3.13",
    749: "3.14",
}


def md_cell(x: str) -> str:
    """Escape pipes so a title like ``X | Y`` cannot split a table row."""
    return (x or "").replace("|", r"\|")


def load(name):
    p = DATA / name
    if not p.exists():
        sys.exit("missing %s - run scripts/refresh_reference_data.py" % p)
    return json.loads(p.read_text(encoding="utf-8"))


def main() -> int:
    peps = load_index()  # official python/peps, not the old scrape
    rels = load("python_releases.json")
    today = dt.date.today()

    rows = []
    for pep, wave in sorted(SUPPLIED.items()):
        rows.append(build(pep, wave, peps, rels, today, proposed=False))
    for pep, why in sorted(PROPOSED_ADDITIONS.items()):
        r = build(pep, None, peps, rels, today, proposed=True)
        r["proposed_because"] = why
        rows.append(r)

    payload = {
        "generated": today.isoformat(),
        "window_years": WINDOW_YEARS,
        "sources": {
            "peps": "sim_miner/data/pep_registry.json (from github.com/python/peps)",
            "releases": "sim_miner/data/python_releases.json (peps.python.org api, cross-checked against endoflife.date)",
        },
        "note": "Windows are release_date -/+ %d year. A window ending after `generated` is "
        "incomplete - the post-release half has not happened yet." % WINDOW_YEARS,
        "idioms": rows,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=1) + "\n", encoding="utf-8")

    md = [
        "# Idiom mining schedule\n",
        "**Generated %s from [`scripts/build_idiom_schedule.py`](../scripts/build_idiom_schedule.py).** "
        "Do not edit by hand.\n" % today.isoformat(),
        "Windows are **release date ± %d year**, per the stage-3 decision. Versions and dates come "
        "from SIM's verified PEP index and release table, not from transcription.\n"
        % WINDOW_YEARS,
    ]

    mism = [
        r
        for r in rows
        if r.get("version_as_supplied")
        and r["version_as_supplied"] != r["python_version"]
    ]
    if mism:
        md.append("## Corrections to the supplied table\n")
        md.append("| PEP | as supplied | verified | title |")
        md.append("|---|---|---|---|")
        for r in mism:
            md.append(
                "| %s | `%s` | **`%s`** | %s |"
                % (
                    r["pep"],
                    r["version_as_supplied"],
                    r["python_version"],
                    md_cell(r["title"]),
                )
            )
        md.append("\nAll four look like the same paste truncation (`3.10` → `3.1`).\n")

    for wave, title in [
        (1, "Wave 1 — the first five"),
        (2, "Wave 2"),
        (0, "Scheduled, not yet started"),
        (None, "Proposed additions (not in the supplied table)"),
    ]:
        sel = [r for r in rows if r["wave"] == wave]
        if not sel:
            continue
        md.append("\n## %s\n" % title)
        md.append("| PEP | title | ver | released | window | SIM detector | pairable |")
        md.append("|---|---|---|---|---|---|---|")
        for r in sorted(sel, key=lambda x: (x["release_date"] or "9999")):
            md.append(
                "| **%s** | %s | %s | %s | %s | %s | %s |"
                % (
                    r["pep"],
                    md_cell(r["title"][:44]),
                    r["python_version"] or "—",
                    r["release_date"] or "—",
                    (
                        (
                            "%s → %s%s"
                            % (
                                r["window_start"],
                                r["window_end"],
                                " ⚠ incomplete" if r["window_incomplete"] else "",
                            )
                        )
                        if r["window_start"]
                        else "—"
                    ),
                    r["sim_detector"] or "—",
                    r["pairable"],
                )
            )
        for r in sorted(sel, key=lambda x: x["pep"]):
            if r.get("proposed_because"):
                md.append("\n- **PEP %s** — %s" % (r["pep"], r["proposed_because"]))
    md.append("""
---

## Why `pairable` matters more than it looks

An adoption **rate** needs a denominator. For most typing PEPs there is no legacy
counterpart to count against — there was no prior way to write `Self` or a `TypedDict`.
Those idioms can only be reported as a **usage count over potential-use sites**
(Dyer ICSE 2014), never as a percentage of a legacy form.

`pairable` marks the ones where SIM can currently compute a genuine rate. Of the supplied
table, that is a small minority — which is a finding about the idiom set, and it decides
what the headline chart can even say.
""")
    OUT_MD.write_text("\n".join(md) + "\n", encoding="utf-8", newline="\n")
    inc = sum(1 for r in rows if r["window_incomplete"])
    print(
        "wrote %s and %s — %d idioms, %d with incomplete windows, %d corrections"
        % (OUT_JSON.name, OUT_MD.name, len(rows), inc, len(mism))
    )
    return 0


def build(pep, wave, peps, rels, today, proposed):
    e = peps.get(str(pep)) or {}
    ver = e.get("python_version")
    rel = (rels.get(ver or "") or {}).get("release_date")
    start = end = None
    incomplete = False
    if rel:
        d = dt.date.fromisoformat(rel)
        start = d.replace(year=d.year - WINDOW_YEARS).isoformat()
        end = d.replace(year=d.year + WINDOW_YEARS).isoformat()
        incomplete = dt.date.fromisoformat(end) > today
    return {
        "pep": pep,
        "wave": wave,
        "proposed": proposed,
        "title": e.get("title", "NOT IN INDEX"),
        "status": e.get("status"),
        "python_version": ver,
        "version_as_supplied": AS_SUPPLIED_VERSION.get(pep),
        "release_date": rel,
        "release_state": (rels.get(ver or "") or {}).get("state"),
        "window_start": start,
        "window_end": end,
        "window_incomplete": incomplete,
        "sim_detector": SIM_DETECTORS.get(pep),
        "pairable": SIM_PAIRABLE.get(pep, "unknown"),
    }


# From sim/taxonomy/idioms.py as it stood 2026-09-26. NOTE: PR #1 replaces that
# module with sim_miner/taxonomy.py; re-read before relying on these.
SIM_DETECTORS = {
    8: "15 idioms (style)",
    484: "annotation-resolvability",
    526: "variable-annotations",
    544: "protocol, runtime-checkable-protocol",
    589: "typed-dict",
    604: "union-syntax",
    585: "builtin-generics, abc-imports",
}
SIM_PAIRABLE = {
    8: "yes",
    484: "yes",
    526: "no",
    544: "no",
    589: "no",
    604: "**yes**",
    585: "yes",
}

if __name__ == "__main__":
    raise SystemExit(main())
