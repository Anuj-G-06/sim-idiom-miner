"""Extract each Python version's FIRST pre-release date from its schedule PEP.

Why this exists: Dyer (ICSE 2014) found that every Java language feature was used
*before* its official release — "indicating anticipation of such features" — and
attributed it to compiler support. The Python analogue needs the date the first
alpha shipped, not the date the final release did. Cutting eligibility at the
final release date would delete every anticipation event we are looking for.

Each version's schedule PEP is already recorded in SIM's release table as
`source_pep`. This reads those PEPs from peps.python.org and pulls the earliest
`3.x.0 alpha 1` / `beta 1` / `candidate 1` date it can find.

    python scripts/build_prerelease_dates.py [--offline]
"""

from __future__ import annotations

import datetime as dt
import html as htmllib
import json
import pathlib
import re
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"  # was sim/taxonomy/ - see data/README.md
CACHE = ROOT / ".pep-cache"
OUT = ROOT.parent / "data" / "external" / "prerelease-dates.json"

UA = "sim_miner/0.2 (academic study of PEP idiom adoption)"

# Versions our idiom set actually needs.
WANTED = [
    "3.0",
    "3.5",
    "3.6",
    "3.7",
    "3.8",
    "3.9",
    "3.10",
    "3.11",
    "3.12",
    "3.13",
    "3.14",
]

MONTHS = (
    "January February March April May June July August September October "
    "November December"
).split()
MONTH_RE = "|".join(MONTHS) + "|" + "|".join(m[:3] for m in MONTHS)

# "3.12.0 alpha 1: Monday, 2022-10-24" and the older "Python 3.5.0 alpha 1: February 8, 2015"
ISO_RE = re.compile(
    r"(?P<ver>\d+\.\d+)\.0\s+(?P<kind>alpha|beta|candidate|rc)\s*(?P<num>\d+)?\s*:?\s*"
    r"(?:[A-Za-z]+,?\s*)?(?P<date>\d{4}-\d{2}-\d{2})",
    re.I,
)
LONG_RE = re.compile(
    r"(?P<ver>\d+\.\d+)\.0\s+(?P<kind>alpha|beta|candidate|rc)\s*(?P<num>\d+)?\s*:?\s*"
    r"(?P<date>(?:%s)\.?\s+\d{1,2},?\s+\d{4})" % MONTH_RE,
    re.I,
)

RANK = {"alpha": 0, "beta": 1, "candidate": 2, "rc": 2}


def fetch(pep: int, offline: bool) -> str | None:
    CACHE.mkdir(exist_ok=True)
    f = CACHE / ("pep-%04d.html" % pep)
    if f.exists():
        return f.read_text(encoding="utf-8", errors="replace")
    if offline:
        return None
    url = "https://peps.python.org/pep-%04d/" % pep
    p = subprocess.run(
        ["curl", "-sS", "-L", "--max-time", "45", "-H", "User-Agent: " + UA, url],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if p.returncode != 0 or "<html" not in (p.stdout or "").lower():
        return None
    f.write_text(p.stdout, encoding="utf-8")
    time.sleep(0.6)
    return p.stdout


def detag(s: str) -> str:
    s = re.sub(r"(?s)<(script|style).*?</\1>", " ", s)
    return re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"(?s)<[^>]+>", " ", s))).strip()


def parse_long(s: str) -> str | None:
    s = s.replace(",", " ").replace(".", " ")
    for fmt in ("%B %d %Y", "%b %d %Y"):
        try:
            return dt.datetime.strptime(" ".join(s.split()), fmt).date().isoformat()
        except ValueError:
            continue
    return None


def earliest(text: str, version: str) -> dict | None:
    hits = []
    for rx, conv in ((ISO_RE, lambda d: d), (LONG_RE, parse_long)):
        for m in rx.finditer(text):
            if m.group("ver") != version:
                continue
            iso = conv(m.group("date"))
            if not iso:
                continue
            hits.append(
                {
                    "date": iso,
                    "kind": m.group("kind").lower(),
                    "num": m.group("num") or "",
                    "quote": " ".join(m.group(0).split()),
                }
            )
    if not hits:
        return None
    hits.sort(key=lambda h: (h["date"], RANK.get(h["kind"], 9)))
    return hits[0]


def main() -> int:
    offline = "--offline" in sys.argv
    rels = json.loads((DATA / "python_releases.json").read_text(encoding="utf-8"))

    out, missing = {}, []
    for v in WANTED:
        rec = rels.get(v) or {}
        pep = rec.get("source_pep")
        final = rec.get("release_date")
        if not pep:
            missing.append((v, "no source_pep in our release table"))
            continue
        doc = fetch(int(pep), offline)
        if not doc:
            missing.append((v, "could not fetch PEP %s" % pep))
            continue
        hit = earliest(detag(doc), v)
        if not hit:
            missing.append((v, "no X.0 alpha/beta/rc date found in PEP %s" % pep))
            print("  %-5s  MISS (schedule PEP %s)" % (v, pep))
            continue
        lead = None
        if final:
            lead = (
                dt.date.fromisoformat(final) - dt.date.fromisoformat(hit["date"])
            ).days
        out[v] = {
            "version": v,
            "schedule_pep": int(pep),
            "source_url": "https://peps.python.org/pep-%04d/" % int(pep),
            "first_prerelease": hit["date"],
            "first_prerelease_kind": hit["kind"],
            "quote": hit["quote"],
            "final_release": final,
            "anticipation_window_days": lead,
        }
        print(
            "  %-5s  %s %s %-8s -> final %s  (%s days early)  [PEP %s]"
            % (v, hit["date"], hit["kind"], hit["num"], final, lead, pep)
        )

    OUT.write_text(
        json.dumps(
            {
                "generated": dt.date.today().isoformat(),
                "what": "first X.Y.0 pre-release date per Python version, from that version's schedule PEP",
                "why": "Dyer ICSE 2014 RQ1 - eligibility must be cut at the pre-release date, not the "
                "final release, or every anticipation event is discarded",
                "source": "peps.python.org, schedule PEP recorded as source_pep in data/python_releases.json",
                "missing": missing,
                "versions": out,
            },
            indent=1,
        )
        + "\n",
        encoding="utf-8",
    )
    print("\nresolved %d/%d; missing: %s" % (len(out), len(WANTED), missing or "none"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
