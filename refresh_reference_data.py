r"""Refresh the vendored reference data (PEP index + Python release dates).

    python refresh_reference_data.py

Both datasets are VENDORED so the pipeline runs offline and deterministically;
this script is the only part that touches the network, and it is run
deliberately rather than on every analysis.

Python release dates are parsed from the official "Python X.Y Release Schedule"
PEPs on peps.python.org. Two date formats occur:

    3.10.0 final: Monday, 2021-10-04      (modern, ISO)
    3.4.0 final: March 16, 2014           (older, prose)

Every parsed date is independently cross-checked against endoflife.date. A
disagreement is reported and the entry is marked, never silently averaged or
preferred - if two sources disagree about a fact, that is exactly the kind of
thing that should be visible.
"""

from __future__ import annotations

import json
import re
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
TAXONOMY = HERE / "taxonomy"

PEPS_API = "https://peps.python.org/api/peps.json"
EOL_API = "https://endoflife.date/api/python.json"

MONTHS = {m.lower(): i for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June",
     "July", "August", "September", "October", "November", "December"], start=1)}

ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _get(url: str, timeout: int = 60) -> bytes:
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read()


def _text(html: bytes) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.decode("utf-8", "replace")))


def _parse_date(raw: str) -> str | None:
    """Accept '2021-10-04' or 'March 16, 2014'; return ISO or None."""
    raw = raw.strip().rstrip(",")
    if ISO.match(raw):
        return raw
    m = re.match(r"^([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4})$", raw)
    if m and m.group(1).lower() in MONTHS:
        return f"{int(m.group(3)):04d}-{MONTHS[m.group(1).lower()]:02d}-{int(m.group(2)):02d}"
    return None


def fetch_pep_index() -> dict:
    return json.loads(_get(PEPS_API).decode("utf-8", "replace"))


def fetch_release_dates(index: dict) -> dict:
    schedules: dict[str, int] = {}
    for key, rec in index.items():
        m = re.match(r"^Python (\d+\.\d+) Release Schedule$", rec.get("title", ""))
        if m:
            schedules[m.group(1)] = int(key)

    try:
        eol = {str(e["cycle"]): e.get("releaseDate") for e in json.loads(_get(EOL_API).decode())}
    except Exception as exc:  # cross-check is optional, never fatal
        print(f"  cross-check unavailable ({type(exc).__name__}) - proceeding without it")
        eol = {}

    out: dict[str, dict] = {}
    for ver, pep in sorted(schedules.items(), key=lambda kv: tuple(map(int, kv[0].split(".")))):
        parsed = None
        try:
            txt = _text(_get(f"https://peps.python.org/pep-{pep:04d}/"))
            m = re.search(
                rf"{re.escape(ver)}\.0\s+final\s*:?\s*(?:\w+day,\s*)?"
                r"(\d{4}-\d{2}-\d{2}|[A-Za-z]+\s+\d{1,2},?\s+\d{4})",
                txt, re.I,
            )
            if m:
                parsed = _parse_date(m.group(1))
        except Exception as exc:
            print(f"  {ver}: fetch failed ({type(exc).__name__})")

        cross = eol.get(ver)
        status = "ok"
        if parsed is None:
            status = "unparsed - falling back to cross-check" if cross else "unparsed - no date available"
        agrees = None
        if parsed and cross:
            agrees = parsed == cross
            if not agrees:
                status = f"DISAGREEMENT: peps.python.org={parsed} endoflife.date={cross}"

        out[ver] = {
            "release_date": parsed or (cross if parsed is None else parsed),
            "source": "peps.python.org" if parsed else ("endoflife.date" if cross else None),
            "source_pep": pep,
            "crosscheck_endoflife": cross,
            "crosscheck_agrees": agrees,
            "parse_status": status,
        }
    return out


def main() -> int:
    TAXONOMY.mkdir(parents=True, exist_ok=True)
    print("fetching PEP index ...")
    index = fetch_pep_index()
    slim = {k: {"title": v["title"], "python_version": v.get("python_version"),
                "status": v.get("status"), "type": v.get("type"),
                "created": v.get("created")}
            for k, v in index.items()}
    (TAXONOMY / "peps_index.json").write_text(
        json.dumps(slim, indent=0, sort_keys=True), encoding="utf-8")
    print(f"  vendored {len(slim)} PEPs -> taxonomy/peps_index.json")

    print("fetching Python release dates ...")
    releases = fetch_release_dates(index)
    agree = sum(1 for r in releases.values() if r["crosscheck_agrees"] is True)
    disagree = [v for v, r in releases.items() if r["crosscheck_agrees"] is False]
    missing = [v for v, r in releases.items() if not r["release_date"]]

    payload = {
        "_meta": {
            "description": "Python final release dates parsed from the official "
                           "'Python X.Y Release Schedule' PEPs on peps.python.org.",
            "crosscheck": f"Independently compared against endoflife.date: {agree} agreed, "
                          f"{len(disagree)} disagreed.",
            "disagreements": disagree,
            "missing": missing,
            "regenerate_with": "python refresh_reference_data.py",
        }
    }
    payload.update(releases)
    (TAXONOMY / "python_releases.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")

    for ver in sorted(releases, key=lambda v: tuple(map(int, v.split(".")))):
        r = releases[ver]
        flag = "ok" if r["crosscheck_agrees"] is not False else "DISAGREE"
        print(f"  {ver:5s} {str(r['release_date']):12s} {r['source'] or '-':18s} {flag}")
    print(f"\nagreed={agree} disagreed={len(disagree)} missing={len(missing)}")
    return 1 if disagree else 0


if __name__ == "__main__":
    raise SystemExit(main())
