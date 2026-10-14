"""The PEP registry — what parameterises layer 1.

Selecting a set of PEPs is the user's actual input. Everything else follows
from it:

    required_floor   the highest interpreter version any selected PEP needs.
                     A repo whose floor never reaches it could not have used
                     the set unconditionally, so including it only adds rows
                     whose absence is impossibility rather than choice.
    date_window      earliest release minus a year to latest release plus a
                     year. Applied at ANALYSIS time, not as a mining filter -
                     filtering commits by date would delete the anticipation
                     events the study exists to find.

Read from `idiom-schedule.json`, which is generated from the verified PEP index
and release table. Nothing here is typed by hand.
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEDULE = ROOT.parent / "data" / "external" / "idiom-schedule.json"

Version = tuple[int, int]


@dataclass(frozen=True)
class Pep:
    number: int
    title: str
    python_version: Version | None
    release_date: dt.date | None
    status: str


def _version(s: str | None) -> Version | None:
    if not s:
        return None
    parts = s.split(".")
    return (int(parts[0]), int(parts[1]))


def load_registry(path: Path | None = None) -> dict[int, Pep]:
    data = json.loads((path or SCHEDULE).read_text(encoding="utf-8"))
    out: dict[int, Pep] = {}
    for r in data["idioms"]:
        out[r["pep"]] = Pep(
            number=r["pep"],
            title=r["title"],
            python_version=_version(r.get("python_version")),
            release_date=(
                dt.date.fromisoformat(r["release_date"])
                if r.get("release_date")
                else None
            ),
            status=r.get("status", ""),
        )
    return out


def _select(peps: list[int], registry: dict[int, Pep] | None = None) -> list[Pep]:
    check_allowed(peps)
    reg = registry or load_registry()
    missing = [p for p in peps if p not in reg]
    if missing:
        raise KeyError("not in the registry: %s" % ", ".join(map(str, missing)))
    return [reg[p] for p in peps]


def required_floor(
    peps: list[int], registry: dict[int, Pep] | None = None
) -> Version | None:
    """Highest version the selection needs. None if no selected PEP is versioned."""
    versions = [p.python_version for p in _select(peps, registry) if p.python_version]
    return max(versions) if versions else None


def date_window(
    peps: list[int], years: int = 1, registry: dict[int, Pep] | None = None
) -> tuple[dt.date, dt.date] | None:
    """Earliest release − `years` to latest release + `years`."""
    dates = [p.release_date for p in _select(peps, registry) if p.release_date]
    if not dates:
        return None
    lo, hi = min(dates), max(dates)
    return (lo.replace(year=lo.year - years), hi.replace(year=hi.year + years))


def versions_for(
    peps: list[int], registry: dict[int, Pep] | None = None
) -> dict[Version, list[int]]:
    """Group the selection by the Python version that shipped each PEP."""
    out: dict[Version, list[int]] = {}
    for p in _select(peps, registry):
        if p.python_version:
            out.setdefault(p.python_version, []).append(p.number)
    return {v: sorted(ns) for v, ns in sorted(out.items())}


# Reference data lives in the repo-wide data/external/, not beside
# this package. See sim_miner/paths.py for the whole layout.
REGISTRY = ROOT.parent / "data" / "external" / "pep_registry.json"


def load_index(path: Path | None = None) -> dict[str, dict]:
    """Flat `{"604": {...}}` view of the registry.

    Replaces the scraped `data/peps_index.json`, which carried the same field
    names but had already drifted from upstream: PEP 619 still read Active when
    it is Final, 818 said 3.15 rather than 3.16, 825 Draft rather than
    Provisional, and seven PEPs were missing. Built from python/peps now, so a
    rebuild is a reviewable diff instead of a silent re-scrape.
    """
    data = json.loads((path or REGISTRY).read_text(encoding="utf-8"))
    return data["peps"]


ALLOWLIST = ROOT.parent / "data" / "external" / "idiom_set.json"


class NotAllowed(Exception):
    """A PEP that exists upstream but is outside the declared scope."""


@dataclass(frozen=True)
class AllowEntry:
    pep: int
    wave: int
    name: str
    level: str


def load_allowlist(path: Path | None = None) -> dict[int, AllowEntry]:
    """The declared scope: only these PEPs may be scraped, mined or processed.

    744 PEPs exist upstream. Without a declared set the corpus stops being about
    anything in particular and scope creep is invisible. Adding one here is a
    reviewable diff, which is how the benchmark is meant to grow.
    """
    data = json.loads((path or ALLOWLIST).read_text(encoding="utf-8"))
    return {
        e["pep"]: AllowEntry(e["pep"], e["wave"], e["name"], e["level"])
        for e in data["peps"]
    }


def check_allowed(peps: list[int]) -> None:
    allow = load_allowlist()
    out = [p for p in peps if p not in allow]
    if out:
        raise NotAllowed(
            "outside the declared idiom set: %s. Add to data/idiom_set.json "
            "if in scope." % ", ".join(map(str, out))
        )
