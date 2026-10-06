"""The interpreter floor, per commit — a step function, not a scalar.

Why this matters: an idiom that needs Python 3.10 cannot be used unconditionally
in a project whose floor is 3.8, so its absence there is correct rather than a
defect. Score it as non-adoption and you manufacture a finding. The floor is
therefore the gate on eligibility, and it moves over time:

    psf/requests   3.3 -> 3.4 -> 3.5 -> 3.6 -> 3.7 -> 3.8 -> 3.9 -> 3.10
                   and the declaring file moved setup.py -> pyproject.toml

Three traps this module exists to avoid, all found on real data:

  1. `requires-python` is a SET expression, not a bound. requests v2.27.0 says
     ">=2.7, !=3.0.*, ..., !=3.5.*". Grab the first number and you report 2.7;
     the effective Python-3 floor is 3.6.
  2. `python_requires` did not exist before ~2015. For early history the trove
     classifiers are the only declared signal, and they give a SET, not a floor.
  3. Versions are tuples. As a float 3.10 is 3.1, which sorts below 3.5.
"""
from __future__ import annotations

import bisect
import datetime as dt
import re
from dataclasses import dataclass

Version = tuple[int, int]

_VER = re.compile(r"(\d+)\.(\d+)")


def _parse_version(text: str) -> Version | None:
    m = _VER.search(text)
    return (int(m.group(1)), int(m.group(2))) if m else None


def _excluded(spec: str) -> set[Version]:
    """Versions ruled out by `!=X.Y.*` clauses."""
    out = set()
    for clause in spec.split(","):
        clause = clause.strip()
        if clause.startswith("!="):
            v = _parse_version(clause)
            if v:
                out.add(v)
    return out


def _lower_bound(spec: str) -> Version | None:
    for clause in spec.split(","):
        clause = clause.strip()
        if clause.startswith(">="):
            return _parse_version(clause)
        if clause.startswith(">"):
            v = _parse_version(clause)
            if v:
                return (v[0], v[1] + 1)
    return None


def effective_floor(requires_python: str | None,
                    classifiers: list[str],
                    *, python3_only: bool = False) -> Version | None:
    """Lowest Python version the project claims to support.

    `python3_only` answers the different question "what is the lowest Python 3
    a py3-only feature must clear", which is what syntax-level idioms need: a
    project still supporting 2.7 cannot use py3 syntax at all, but once you have
    established that, the 3.x floor is what gates individual idioms.

    Returns None when nothing is declared — unknown, never a guess.
    """
    candidates: list[Version] = []

    if requires_python:
        lo = _lower_bound(requires_python)
        excl = _excluded(requires_python)
        if lo:
            v = lo
            # walk up past any excluded minor versions in the same major line
            while v in excl:
                v = (v[0], v[1] + 1)
            candidates.append(v)
            if python3_only:
                v3 = (3, 0) if v[0] < 3 else v
                while v3 in excl:
                    v3 = (3, v3[1] + 1)
                return v3

    parsed = [p for p in (_parse_version(c) for c in classifiers) if p]
    if python3_only:
        parsed = [p for p in parsed if p[0] >= 3]
    candidates.extend(parsed)

    return min(candidates) if candidates else None



@dataclass(frozen=True)
class FloorChange:
    """One observed state of a packaging file."""
    date: dt.date
    source_file: str
    requires_python: str | None
    classifiers: list[str]


@dataclass(frozen=True)
class FloorPeriod:
    effective_from: dt.date
    effective_to: dt.date | None       # None = still in effect
    floor: Version | None
    ceiling: Version | None
    source_file: str
    confidence: str                    # "declared" | "inferred_from_classifiers"


_CI_NAMES = (".travis.yml", "tox.ini", "noxfile.py", ".python-version")


def _is_ci(source_file: str) -> bool:
    return (source_file.startswith(".github/workflows/")
            or source_file.endswith(_CI_NAMES))


def build_timeline(changes: list[FloorChange]) -> list[FloorPeriod]:
    """Collapse observed states into periods, newest bound closing the previous."""
    ordered = sorted(changes, key=lambda c: c.date)
    periods: list[FloorPeriod] = []
    for i, c in enumerate(ordered):
        floor = effective_floor(c.requires_python, c.classifiers)
        parsed = [p for p in (_parse_version(x) for x in c.classifiers) if p]
        ceiling = max(parsed) if parsed else None
        if c.requires_python:
            conf = "declared"
        elif _is_ci(c.source_file):
            # A test matrix is a weaker claim than requires-python and a
            # different one from a trove classifier, so a consumer can
            # discount it on its own terms.
            conf = "inferred_from_ci"
        else:
            conf = "inferred_from_classifiers"
        end = ordered[i + 1].date if i + 1 < len(ordered) else None
        if periods and periods[-1].floor == floor and periods[-1].ceiling == ceiling:
            prev = periods.pop()
            periods.append(FloorPeriod(prev.effective_from, end, floor, ceiling,
                                       prev.source_file, prev.confidence))
            continue
        periods.append(FloorPeriod(c.date, end, floor, ceiling, c.source_file, conf))
    return periods


def floor_at(timeline: list[FloorPeriod], when: dt.date) -> Version | None:
    """The floor in effect at `when`. None if nothing was declared yet.

    Judging a 2016 commit against today's floor would mark thousands of files
    eligible for idioms that did not exist when they were written, so the
    lookup is always point-in-time.
    """
    starts = [p.effective_from for p in timeline]
    i = bisect.bisect_right(starts, when) - 1
    return timeline[i].floor if i >= 0 else None
