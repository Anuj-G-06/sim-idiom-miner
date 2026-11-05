"""Canonical Python release table, cross-checked across independent sources.

The canonical date of a feature release X.Y is the "X.Y.0 final" stage in
peps.python.org/api/python-releases.json - the release managers' own record,
the same data the release-schedule PEPs are built from. Each stage carries a
state of "actual" or "expected", which is what separates a shipped release
from a scheduled one (3.15 and 3.16 are still "expected" at snapshot time).

Two further sources are compared against it, never averaged into it:
python.org's downloads API and endoflife.date. Disagreements are reported
with both values, so a reader can see them instead of trusting a silent pick.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"

FINAL_STAGE = re.compile(r"^(\d+)\.(\d+)\.(\d+) final$")


def vkey(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in v.split("."))


def load_release_data() -> dict:
    return json.loads((RAW / "python-releases.json").read_text(encoding="utf-8"))


def micro_releases(data: dict | None = None) -> dict[str, dict]:
    """Every final release (X.Y.Z) with its date and actual/expected state."""
    data = data or load_release_data()
    out: dict[str, dict] = {}
    for stages in data["releases"].values():
        for s in stages:
            m = FINAL_STAGE.match(s["stage"])
            if m:
                out[".".join(m.groups())] = {"date": s["date"], "state": s["state"]}
    return out


def feature_releases(data: dict | None = None) -> list[dict]:
    data = data or load_release_data()
    micro = micro_releases(data)
    rows = []
    for ver, md in sorted(data["metadata"].items(), key=lambda kv: vkey(kv[0])):
        final = micro.get(f"{ver}.0")
        beta1 = next((s for s in data["releases"].get(ver, []) if s["stage"] == f"{ver}.0 beta 1"), None)
        rows.append({
            "version": ver,
            "schedule_pep": md.get("pep"),
            "release_manager": md.get("release_manager"),
            "branch_status": md.get("status"),
            "start_of_development": md.get("start_of_development"),
            "feature_freeze": md.get("feature_freeze"),
            "beta1_stage_date": beta1["date"] if beta1 else None,
            "metadata_first_release": md.get("first_release"),
            "release_date": final["date"] if final else md.get("first_release"),
            "release_date_source": "X.Y.0 final stage" if final else "metadata first_release",
            "release_state": final["state"] if final else "unknown",
            "end_of_life": md.get("end_of_life"),
        })
    return rows


def cross_check(rows: list[dict]) -> list[dict]:
    """Compare each X.Y.0 date with python.org and endoflife.date."""
    pyorg = json.loads((RAW / "pyorg-releases.json").read_text(encoding="utf-8"))
    by_name = {r["name"]: r["release_date"][:10] for r in pyorg if r.get("release_date")}
    eol = {str(e["cycle"]): e.get("releaseDate") for e in
           json.loads((RAW / "endoflife-python.json").read_text(encoding="utf-8"))}
    out = []
    for r in rows:
        v = r["version"]
        po = by_name.get(f"Python {v}.0") or by_name.get(f"Python {v}")
        eo = eol.get(v)
        checks = {"python.org": po, "endoflife.date": eo,
                  "metadata first_release": r["metadata_first_release"]}
        disagreements = {k: val for k, val in checks.items() if val and val != r["release_date"]}
        out.append({
            "version": v,
            "canonical": r["release_date"],
            "state": r["release_state"],
            **{f"check_{k}": val for k, val in checks.items()},
            "sources_compared": sum(1 for val in checks.values() if val),
            "disagreements": disagreements,
        })
    return out


def release_lookup() -> dict[str, dict]:
    """version string ('3.8' or '2.7.9') -> {'date', 'state'}; feature and micro releases."""
    data = load_release_data()
    look = {k: v for k, v in micro_releases(data).items()}
    for r in feature_releases(data):
        look[r["version"]] = {"date": r["release_date"], "state": r["release_state"]}
    return look


if __name__ == "__main__":
    rows = feature_releases()
    for c in cross_check(rows):
        flag = "OK" if not c["disagreements"] else f"DIFF {c['disagreements']}"
        print(f"  {c['version']:5s} {c['canonical']} ({c['state']:8s}) compared={c['sources_compared']}  {flag}")
