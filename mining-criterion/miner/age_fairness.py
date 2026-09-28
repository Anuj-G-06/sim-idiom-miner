"""Age-fair scoring: an idiom cannot be "not adopted" before it exists.

`X | None` (PEP 604) shipped with Python 3.10 on 2021-10-04. A line written in
March 2021 that says `Optional[str]` was not a lazy choice - it was the only
choice. Counting it as non-idiomatic is simply wrong, and on a repo with years
of history that error is not marginal.

So every instance is joined to the authoring date of its line (git blame at the
pinned commit) and compared against the release date of the Python version that
first shipped the idiom:

    available_when_written = line_date >= python_release_date(idiom.pep)

LEGACY instances whose idiom did not yet exist are EXCLUDED from the age-fair
denominator. IDIOMATIC instances are always counted - using an idiom proves it
existed. The result is two rates side by side:

    raw adoption       idiomatic / (idiomatic + all legacy)
    age-fair adoption  idiomatic / (idiomatic + legacy that COULD have been idiomatic)

Both are reported. The gap between them is itself the finding: a large gap means
the raw number was punishing the codebase for its own age.

UNKNOWNS ARE NEVER GUESSED. A line with no blame data, or a PEP whose release
date could not be parsed and which sits above the "predates repo history"
threshold, is bucketed as `unknown` and reported separately - never silently
folded into either side.
"""

from __future__ import annotations

from dataclasses import dataclass

ALWAYS = "always-available"          # style/process PEP, no version gate
AVAILABLE = "available"
NOT_YET = "predates-idiom"
UNKNOWN = "unknown"


@dataclass
class Availability:
    status: str
    line_date: str | None
    release_date: str | None
    reason: str


def _vt(raw: str | None) -> tuple[int, ...] | None:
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


def build_release_lookup(releases: dict) -> dict[tuple[int, ...], str | None]:
    out: dict[tuple[int, ...], str | None] = {}
    for ver, rec in releases.items():
        v = _vt(ver)
        if v:
            out[v] = (rec or {}).get("release_date")
    return out


def predates_repo_threshold(lookup: dict[tuple[int, ...], str | None], first_commit_date: str | None):
    """Highest Python version whose release is strictly before the repo's first commit.

    Anything at or below this version was available for every line ever written
    in the repo, so a missing release date for such a version is harmless.
    """
    if not first_commit_date:
        return None
    day = first_commit_date[:10]
    best = None
    for v, d in lookup.items():
        if d and d < day and (best is None or v > best):
            best = v
    return best


def availability_for(
    pep_version: str | None,
    line_date: str | None,
    lookup: dict[tuple[int, ...], str | None],
    threshold: tuple[int, ...] | None,
) -> Availability:
    v = _vt(pep_version)
    if v is None:
        return Availability(ALWAYS, line_date, None, "PEP is not gated on a Python release")

    release = lookup.get(v)
    if release is None:
        if threshold is not None and v <= threshold:
            return Availability(
                ALWAYS, line_date, None,
                f"Python {pep_version} predates the repo's first commit; available for all history",
            )
        return Availability(UNKNOWN, line_date, None, f"no release date known for Python {pep_version}")

    if line_date is None:
        return Availability(UNKNOWN, None, release, "no blame data for this line")

    if line_date >= release:
        return Availability(AVAILABLE, line_date, release,
                            f"line written {line_date}, Python {pep_version} released {release}")
    return Availability(NOT_YET, line_date, release,
                        f"line written {line_date}, BEFORE Python {pep_version} released {release}")


def annotate(instances: list[dict], blame: dict[str, dict[int, str]], idiom_pep_version,
             lookup, threshold) -> list[dict]:
    """Attach line_date / availability to every instance. Mutates and returns."""
    for inst in instances:
        line_date = blame.get(inst["file"], {}).get(inst["line_start"])
        av = availability_for(idiom_pep_version(inst["idiom_id"]), line_date, lookup, threshold)
        inst["line_date"] = av.line_date or ""
        inst["idiom_released"] = av.release_date or ""
        inst["availability"] = av.status
        inst["availability_reason"] = av.reason
    return instances


def score(instances: list[dict]) -> dict[str, dict]:
    """Per-idiom raw vs age-fair adoption."""
    agg: dict[str, dict] = {}
    for inst in instances:
        a = agg.setdefault(inst["idiom_id"], {
            "idiomatic_n": 0, "legacy_n": 0,
            "legacy_fair_n": 0, "legacy_predates_n": 0, "legacy_unknown_n": 0,
        })
        if inst["verdict"] == "idiomatic":
            a["idiomatic_n"] += 1
            continue
        a["legacy_n"] += 1
        st = inst.get("availability")
        if st in (AVAILABLE, ALWAYS):
            a["legacy_fair_n"] += 1
        elif st == NOT_YET:
            a["legacy_predates_n"] += 1
        else:
            a["legacy_unknown_n"] += 1

    for a in agg.values():
        m = a["idiomatic_n"]
        raw_d = m + a["legacy_n"]
        fair_d = m + a["legacy_fair_n"]
        a["adoption_pct"] = round(100.0 * m / raw_d, 1) if raw_d else ""
        a["adoption_agefair_pct"] = round(100.0 * m / fair_d, 1) if fair_d else ""
        a["agefair_delta"] = (
            round(a["adoption_agefair_pct"] - a["adoption_pct"], 1)
            if raw_d and fair_d else ""
        )
    return agg
