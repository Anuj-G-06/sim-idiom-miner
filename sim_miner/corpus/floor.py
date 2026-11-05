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
from functools import lru_cache

from packaging.specifiers import InvalidSpecifier, SpecifierSet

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


_MAJOR_MINOR = re.compile(r"(\d+)(?:\.(\d+))?")


def _clause_floor(clause: str) -> Version | None:
    """The lowest minor version one clause admits, or None if it sets no lower bound.

    PEP 440 (`>=`, `>`, `~=`, `==`, `===`, with `.*` wildcards) and Poetry
    (`^`, `~`, and a bare version, which Poetry reads as `==`). Run 1 read only
    `>=` and `>`, so `==3.14.*` was no floor at all and a stale CI floor took
    its place (#34).
    """
    clause = clause.strip()
    if not clause or clause.startswith(("<", "!=")) or clause == "*":
        return None
    op = re.match(r"(===|==|~=|>=|>|\^|~)?\s*", clause)
    m = _MAJOR_MINOR.match(clause[op.end():])
    if not m:
        return None
    # "> 3.7" sets the same line as ">= 3.7": pip compares the interpreter's
    # full version, and 3.7.1 > 3.7.
    return (int(m.group(1)), int(m.group(2)) if m.group(2) is not None else 0)


# Every release line a floor can name, and enough patch releases per line to
# see whether a specifier admits any version within it.
_LINES = [(2, n) for n in range(8)] + [(3, n) for n in range(41)] + [(4, 0)]
_PATCHES = range(41)


def _as_pep440(clause: str) -> str:
    """One Poetry clause as PEP 440: `^` and `~` bound below at their version, a bare version is `==`."""
    clause = clause.strip()
    if clause[:1] in ("^", "~") and not clause.startswith("~="):
        return ">=" + clause[1:].strip()
    return "==" + clause if clause[:1].isdigit() else clause


@lru_cache(maxsize=None)
def _lowest_line(spec: str) -> Version | None:
    """The lowest release line with a version the specifier admits, by pip's own test."""
    s = SpecifierSet(spec)
    for line in _LINES:
        if s.contains("%d.%d" % line) or any(s.contains("%d.%d.%d" % (*line, p)) for p in _PATCHES):
            return line
    return None


def _lower_bound(spec: str) -> Version | None:
    """The lowest minor version a whole specifier admits.

    Comma-joined clauses must all hold, and Poetry's `||` alternatives need
    only one, so the loosest alternative wins. Each is resolved with
    `packaging`, the library pip enforces requires-python with; a specifier it
    rejects, such as ">=3.6.*", is read by its tightest plain lower bound.
    """
    floors = []
    for alternative in spec.split("||"):
        clauses = [c.strip() for c in alternative.split(",") if c.strip()]
        bounds = [b for b in (_clause_floor(c) for c in clauses) if b]
        if not bounds:
            continue  # only upper bounds or exclusions: no floor
        try:
            floor = _lowest_line(",".join(_as_pep440(c) for c in clauses))
        except InvalidSpecifier:
            floor = max(bounds)
        if floor:
            floors.append(floor)
    return min(floors) if floors else None


def effective_floor(
    requires_python: str | None, classifiers: list[str], *, python3_only: bool = False
) -> Version | None:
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
    effective_to: dt.date | None  # None = still in effect
    floor: Version | None
    ceiling: Version | None
    source_file: str
    confidence: str  # "declared" | "inferred_from_classifiers"


_CI_NAMES = (".travis.yml", "tox.ini", "noxfile.py", ".python-version")


def _is_ci(source_file: str) -> bool:
    return source_file.startswith(".github/workflows/") or source_file.endswith(
        _CI_NAMES
    )


def _confidence(c: FloorChange) -> str:
    if c.requires_python:
        return "declared"
    if _is_ci(c.source_file):
        return "inferred_from_ci"
    return "inferred_from_classifiers"


# DECLARED sources are ranked by which manifest is authoritative. Only
# requires-python is enforced -- pip refuses to install below it -- and when
# a project migrates to pyproject.toml the old setup.py usually lingers,
# stale, as a shim. The newer manifest wins rather than being averaged with
# the one it replaced.
_MANIFEST_RANK = (("pyproject.toml", 0), ("setup.cfg", 1), ("setup.py", 2))


def _rank(conf: str, source_file: str) -> int:
    if conf != "declared":
        return 10  # every advisory source shares one tier
    name = source_file.rsplit("/", 1)[-1]
    for suffix, r in _MANIFEST_RANK:
        if name == suffix:
            return r
    return 3  # declared somewhere unexpected


def _resolve(state: dict[str, tuple]) -> tuple:
    """Pick one floor from the current state of every source.

    Two different rules, because the sources make two different kinds of
    claim:

      DECLARED (requires-python) is machine-enforced, so the authoritative
      manifest wins outright -- pyproject over setup.cfg over setup.py.

      INFERRED (CI matrices, trove classifiers) are advisory and rot, so
      the LOWEST wins. The asymmetry is deliberate: a floor set too high
      marks a file able to use an idiom it could not, manufacturing
      non-adoption at exactly the boundary being measured. Too low only
      loses data.
    """
    live = [(f, c, ceil, src) for src, (f, c, ceil) in state.items() if f is not None]
    if not live:
        return (None, None, None, None)
    best = min(_rank(c, src) for _f, c, _ceil, src in live)
    tier = [x for x in live if _rank(x[1], x[3]) == best]
    # Within a tier the lowest floor wins; for declared manifests the tier
    # is normally a single file, so this only settles genuine ties.
    floor, conf, _ceil, src = min(tier, key=lambda x: x[0])
    ceilings = [x[2] for x in live if x[2] is not None]
    return (floor, conf, max(ceilings) if ceilings else None, src)


def build_timeline(changes: list[FloorChange]) -> list[FloorPeriod]:
    """Resolve many sources into one floor per period.

    Each source keeps its OWN state and they are read together at every
    moment. Merging every observation into a single event stream let
    whichever file was edited last set the floor, and since setup.py
    declares the minimum supported while a workflow declares what is
    tested, the result oscillated: havakv/pycox read
    2.7 -> 3.7 -> 3.6 -> 3.7 -> 3.6 -> 3.8 -> 3.9 -> 3.8 -> 3.9, which no
    project did. Three different claims were being treated as one.
    """
    ordered = sorted(changes, key=lambda c: c.date)
    state: dict[str, tuple] = {}  # source_file -> (floor, confidence, ceiling)
    periods: list[FloorPeriod] = []

    for i, c in enumerate(ordered):
        parsed = [p for p in (_parse_version(x) for x in c.classifiers) if p]
        state[c.source_file] = (
            effective_floor(c.requires_python, c.classifiers),
            _confidence(c),
            max(parsed) if parsed else None,
        )
        floor, conf, ceiling, src = _resolve(state)
        end = ordered[i + 1].date if i + 1 < len(ordered) else None

        if periods and periods[-1].floor == floor and periods[-1].ceiling == ceiling:
            prev = periods.pop()
            periods.append(
                FloorPeriod(
                    prev.effective_from,
                    end,
                    floor,
                    ceiling,
                    prev.source_file,
                    prev.confidence,
                )
            )
            continue
        periods.append(
            FloorPeriod(
                c.date,
                end,
                floor,
                ceiling,
                src or c.source_file,
                conf or _confidence(c),
            )
        )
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
