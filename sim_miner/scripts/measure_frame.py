"""Measure the shape of the candidate frame, so the corpus cut is chosen from data.

No thresholds are assumed here. This asks GitHub how many Python repositories sit
in each star band and each creation-year band, and writes the counts out for
plotting. The point is to replace "take the top 200" with a cut you can see.

Unauthenticated search is limited to ~10 requests/minute, so calls are paced.

    python scripts/measure_frame.py
"""

from __future__ import annotations

import datetime as dt
import json
import pathlib
import subprocess
import sys
import time
import urllib.parse

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT.parent / "data" / "external" / "frame-distribution.json"

API = "https://api.github.com/search/repositories"
BASE = "language:Python fork:false"
PACE = 7.0  # seconds between calls; unauth search is ~10/min

STAR_BANDS = [10, 25, 50, 100, 250, 500, 1000, 2500, 5000, 10000, 25000]
CREATED_BANDS = [
    ("<2012-01-01", "created:<2012-01-01"),
    ("2012-2014", "created:2012-01-01..2014-12-31"),
    ("2015-2017", "created:2015-01-01..2017-12-31"),
    ("2018-2020", "created:2018-01-01..2020-12-31"),
    ("2021-2023", "created:2021-01-01..2023-12-31"),
    ("2024-2026", "created:2024-01-01..2026-12-31"),
]
CREATED_AT_STARS = 500  # creation-year profile is measured at this band


def count(q: str) -> int | None:
    url = API + "?" + urllib.parse.urlencode({"q": q, "per_page": 1})
    p = subprocess.run(
        [
            "curl",
            "-sS",
            "-L",
            "--max-time",
            "40",
            "-H",
            "Accept: application/vnd.github+json",
            "-H",
            "User-Agent: sim_miner-frame-measure",
            url,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    try:
        d = json.loads(p.stdout)
    except Exception:
        return None
    if "total_count" not in d:
        print("      api: %s" % d.get("message"))
        return None
    return d["total_count"]


def main() -> int:
    today = dt.date.today().isoformat()
    stars, created = {}, {}

    print("star bands (cumulative, >= N):")
    for n in STAR_BANDS:
        c = count("%s stars:>=%d" % (BASE, n))
        stars[n] = c
        print("   >=%-6d %s" % (n, "{:,}".format(c) if c is not None else "FAILED"))
        sys.stdout.flush()
        time.sleep(PACE)

    print("\ncreation bands (at stars >= %d):" % CREATED_AT_STARS)
    for label, q in CREATED_BANDS:
        c = count("%s stars:>=%d %s" % (BASE, CREATED_AT_STARS, q))
        created[label] = c
        print("   %-12s %s" % (label, "{:,}".format(c) if c is not None else "FAILED"))
        sys.stdout.flush()
        time.sleep(PACE)

    # per-band (non-cumulative) star counts, derived
    per_band = {}
    ks = [k for k in STAR_BANDS if stars.get(k) is not None]
    for i, k in enumerate(ks):
        hi = ks[i + 1] if i + 1 < len(ks) else None
        per_band["%d-%s" % (k, hi - 1 if hi else "inf")] = (
            stars[k] - stars[hi] if hi else stars[k]
        )

    OUT.write_text(
        json.dumps(
            {
                "measured": today,
                "source": "GitHub search API, total_count",
                "base_query": BASE,
                "stars_cumulative": stars,
                "stars_per_band": per_band,
                "created_bands_at_stars": {
                    "threshold": CREATED_AT_STARS,
                    "counts": created,
                },
            },
            indent=1,
        )
        + "\n",
        encoding="utf-8",
    )
    print("\nwrote %s" % OUT.name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
