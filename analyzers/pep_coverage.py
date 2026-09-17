"""Which PEPs this tool checks, which it does not, and WHY - deterministically.

Every PEP in the official index (738 of them) is placed in exactly one bucket by
a fixed decision tree over index metadata (`type`, `status`, `python_version`).
No judgement is applied inside the tree, so the same index always yields the
same classification.

The tree deliberately bottoms out in a RESIDUAL bucket rather than pretending to
decide the hard cases. A PEP that is Final, Standards Track, and available at the
project's Python floor, but which this tool does not check, lands there. Whether
such a PEP is "checkable at all" is a human judgement - PEP 3147 (pyc repository
directories) has no source-level signature, while PEP 448 (unpacking
generalizations) plainly does. That judgement is NOT automated here; the residual
is listed in full and flagged, so the reader can see exactly what was left out
instead of trusting a silent verdict.

Buckets
-------
covered            an idiom in the taxonomy detects it
registry-context   named in taxonomy/peps.py for context (version-skew
                   explanation, packaging provenance) but no detector exists
not-applicable     excluded by the decision tree, with the reason recorded
out-of-range       requires a Python newer than the project floor, so its
                   ABSENCE is correct rather than a defect
residual           Final + Standards Track + within floor + unchecked -> flagged
"""

from __future__ import annotations

import json
from pathlib import Path

ACCEPTED_STATUSES = {"Final", "Active", "Accepted"}

COVERED = "covered"
REGISTRY_CONTEXT = "registry-context-only"
NOT_APPLICABLE = "not-applicable"
OUT_OF_RANGE = "out-of-range"
RESIDUAL = "residual-unchecked"


def _version_tuple(raw: str | None) -> tuple[int, ...] | None:
    """Highest version in a possibly multi-valued python_version field."""
    if not raw:
        return None
    best = None
    for part in (p.strip() for p in raw.split(",")):
        if not part:
            continue
        try:
            v = tuple(int(x) for x in part.split("."))
        except ValueError:
            continue
        if best is None or v > best:
            best = v
    return best



def _clean_title(title: str) -> str:
    """Strip the reStructuredText markup the official index carries."""
    return title.replace("``", "").replace('\\*', "*").strip()

def classify(
    index: dict,
    peps_with_idiom: set[int],
    peps_in_registry: set[int],
    floor: tuple[int, ...] = (3, 10),
) -> list[dict]:
    rows: list[dict] = []
    for key, rec in index.items():
        try:
            number = int(key)
        except ValueError:
            continue
        ptype = rec.get("type") or ""
        status = rec.get("status") or ""
        pyver = rec.get("python_version")
        ver = _version_tuple(pyver)

        if number in peps_with_idiom:
            bucket, reason = COVERED, "an idiom in the taxonomy detects this PEP"
        elif ptype != "Standards Track":
            bucket, reason = NOT_APPLICABLE, f"{ptype or 'untyped'} PEP - not a language or stdlib feature"
        elif status not in ACCEPTED_STATUSES:
            bucket, reason = NOT_APPLICABLE, f"never shipped (status={status})"
        elif ver is None:
            bucket, reason = NOT_APPLICABLE, "no python_version - not gated on a release"
        elif ver[0] < 3:
            bucket, reason = NOT_APPLICABLE, "Python 2 only"
        elif ver > floor:
            bucket, reason = OUT_OF_RANGE, (
                f"needs Python {pyver}, above the project floor "
                f"{'.'.join(map(str, floor))} - absence is correct, not a defect"
            )
        elif number in peps_in_registry:
            bucket, reason = REGISTRY_CONTEXT, "listed in the PEP registry for context, but no detector implemented"
        else:
            bucket, reason = RESIDUAL, "Final, in-range, and unchecked - see limitation on residual judgement"

        rows.append({
            "pep": f"PEP {number}",
            "number": number,
            "title": _clean_title(rec.get("title") or ""),
            "type": ptype,
            "status": status,
            "python_version": pyver or "",
            "usable_at_floor": "yes" if (ver is None or ver <= floor) else "no",
            "coverage": bucket,
            "reason": reason,
            "deterministic": "yes" if bucket != RESIDUAL else "no - human judgement required",
            "url": f"https://peps.python.org/pep-{number:04d}/",
        })
    rows.sort(key=lambda r: r["number"])
    return rows


def summarize(rows: list[dict]) -> list[dict]:
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["coverage"]] = counts.get(r["coverage"], 0) + 1
    total = len(rows)
    order = [COVERED, REGISTRY_CONTEXT, RESIDUAL, OUT_OF_RANGE, NOT_APPLICABLE]
    out = []
    for bucket in order:
        n = counts.get(bucket, 0)
        out.append({
            "coverage": bucket, "peps": n,
            "pct_of_index": round(100.0 * n / total, 1) if total else 0.0,
        })
    for bucket, n in counts.items():
        if bucket not in order:
            out.append({"coverage": bucket, "peps": n, "pct_of_index": round(100.0 * n / total, 1)})
    out.append({"coverage": "TOTAL", "peps": total, "pct_of_index": 100.0})
    return out


def load_index(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))
