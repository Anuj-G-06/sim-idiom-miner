"""The canonical time index: one row per PEP, every date it has.

    uv run python -m peptime.index

Dates per PEP, and where each comes from:

    created        `Created:` header, via the official API
    first_post /   `Post-History:` header, via the API (public postings of the
      last_post      draft to a mailing list or discuss.python.org)
    entered_repo   first commit that gives the PEP a status (git history)
    decided        first transition INTO a decision status (git history)
    accepted       first transition into Accepted / Provisional / Final
                   (or Active, for Informational and Process PEPs)
    final          first transition into Final - bookkeeping, often late
    ship_date      release date of the earliest Python version listed in
                   `Python-Version:` (official release data; patch-level
                   targets such as 2.7.9 use that patch release)

A decision date is only reported when a TRANSITION is observed. PEPs whose
first recorded status is already a decision in the initial repository import
(2000-07-13) were decided before git history begins; their decision date is
left empty rather than set to the import date.
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from peptime.releases import release_lookup, vkey

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
DERIVED = ROOT / "data" / "derived"

INITIAL_IMPORT = "2000-07-13"
ACCEPT_STATES = {"Accepted", "Provisional", "Final"}
DECISION_STATES = ACCEPT_STATES | {"Rejected", "Withdrawn", "Superseded"}
VERSION_TOKEN = re.compile(r"^\d+\.\d+(?:\.\d+)?$")

OUTCOME_GROUP = {
    "Final": "Final / Active", "Active": "Final / Active",
    "Accepted": "Accepted (not yet Final)", "Provisional": "Accepted (not yet Final)",
    "Superseded": "Superseded", "Rejected": "Rejected", "Withdrawn": "Withdrawn",
    "Deferred": "Deferred", "Draft": "Draft (open)",
}


def pep_date(raw: str | None) -> str | None:
    if not raw:
        return None
    return datetime.strptime(raw.strip(), "%d-%b-%Y").date().isoformat()


POST_DATE = re.compile(r"\b(\d{1,2}-[A-Z][a-z]{2}-\d{4})\b")


def post_dates(raw: str | None) -> tuple[list[str], list[str]]:
    """Dates in `Post-History:`. Newer PEPs write them as RST links,
    `18-Aug-2007 <url>`__, sometimes without a separating comma, so the dates
    are extracted by pattern rather than by splitting."""
    ok, bad = [], []
    for tok in POST_DATE.findall(raw or ""):
        try:
            ok.append(pep_date(tok))
        except ValueError:
            bad.append(tok)
    return sorted(set(ok)), bad


def venue(discussions_to: str | None) -> str:
    d = (discussions_to or "").lower()
    for key in ("discuss.python.org", "python-dev", "python-ideas", "distutils-sig", "typing-sig"):
        if key in d:
            return key
    return "other list" if d else "not recorded"


def first_event(events: list[dict], states: set[str], skip_first: bool = False) -> dict | None:
    for i, e in enumerate(events):
        if i == 0 and skip_first:
            continue
        if e["value"] in states:
            return e
    return None


def build() -> tuple[pd.DataFrame, dict]:
    api = json.loads((RAW / "peps.json").read_text(encoding="utf-8"))
    hist = json.loads((DERIVED / "status_history.json").read_text(encoding="utf-8"))
    rel = release_lookup()
    manifest = json.loads((RAW / "MANIFEST.json").read_text(encoding="utf-8"))
    snapshot = next(s["fetched_at_utc"] for s in manifest["sources"] if s["file"] == "peps.json")[:10]

    rows, bad_posts = [], []
    for key, p in api.items():
        n = int(key)
        h = hist.get(key, {"Status": [], "Python-Version": []})
        st, pv = h["Status"], h["Python-Version"]
        posts, bad = post_dates(p.get("post_history"))
        bad_posts += [(n, b) for b in bad]

        # Decisions: a transition, or a PEP added AFTER the initial import with a decision status.
        pre_history = bool(st) and st[0]["date"][:10] == INITIAL_IMPORT and st[0]["value"] in DECISION_STATES | {"Active"}
        accept_states = ACCEPT_STATES | ({"Active"} if p["type"] != "Standards Track" else set())
        decision_states = DECISION_STATES | ({"Active"} if p["type"] != "Standards Track" else set())
        dec = None if pre_history else first_event(st, decision_states)
        acc = None if pre_history else first_event(st, accept_states)
        fin = first_event(st, {"Final"})
        rej = first_event(st, {"Rejected"})
        wdr = first_event(st, {"Withdrawn"})
        dfr = first_event(st, {"Deferred"})

        # Shipping: earliest release among the listed versions.
        tokens = [t.strip() for t in (p.get("python_version") or "").split(",") if t.strip()]
        cands = [(t, rel[t]) for t in tokens if VERSION_TOKEN.match(t) and t in rel]
        actual = sorted((r["date"], t) for t, r in cands if r["state"] == "actual")
        expected = sorted((r["date"], t) for t, r in cands if r["state"] == "expected")
        first_ship = actual[0] if actual else (expected[0] if expected else None)
        ship_state = ("actual" if actual else "expected") if first_ship else None

        retargets = max(0, len(pv) - 1)
        rows.append({
            "number": n,
            "title": p["title"],
            "type": p["type"],
            "status": p["status"],
            "outcome_group": OUTCOME_GROUP.get(p["status"], p["status"]),
            "topics": [t.strip() for t in (p.get("topic") or "").split(",") if t.strip()],
            "authors": p.get("author_names") or [],
            "n_authors": len(p.get("author_names") or []),
            "venue": venue(p.get("discussions_to")),
            "python_version": p.get("python_version") or "",
            "version_tokens_unmatched": [t for t in tokens if t not in dict(cands)],
            "created": pep_date(p.get("created")),
            "n_posts": len(posts),
            "first_post": posts[0] if posts else None,
            "last_post": posts[-1] if posts else None,
            "entered_repo": st[0]["date"][:10] if st else None,
            "first_status": st[0]["value"] if st else None,
            "last_git_status": st[-1]["value"] if st else None,
            "decided": dec["date"][:10] if dec else None,
            "decided_as": dec["value"] if dec else None,
            "accepted": acc["date"][:10] if acc else None,
            "final": fin["date"][:10] if fin else None,
            "rejected": rej["date"][:10] if rej else None,
            "withdrawn": wdr["date"][:10] if wdr else None,
            "first_deferred": dfr["date"][:10] if dfr else None,
            "decided_before_history": pre_history,
            "n_status_changes": max(0, len(st) - 1),
            "status_path": " > ".join(e["value"] for e in st),
            "n_retargets": retargets,
            "version_path": " > ".join(e["value"] for e in pv),
            "ship_version": first_ship[1] if first_ship else None,
            "ship_date": first_ship[0] if first_ship else None,
            "ship_state": ship_state,
            "resolution": p.get("resolution") or "",
            "url": p["url"],
        })
    df = pd.DataFrame(rows).sort_values("number").reset_index(drop=True)

    # ---- validation ------------------------------------------------------
    have = df[df["last_git_status"].notna()]
    mism = have[have["last_git_status"] != have["status"]]
    # resolution URLs that embed a month: .../pipermail/<list>/2018-July/...
    months = {m: i for i, m in enumerate(["January", "February", "March", "April", "May", "June", "July",
                                           "August", "September", "October", "November", "December"], 1)}
    res_checks = []
    for r in df.itertuples():
        m = re.search(r"/(\d{4})-(" + "|".join(months) + r")/", r.resolution)
        if m and isinstance(r.decided, str):
            ry, rm = int(m.group(1)), months[m.group(2)]
            dy, dm = int(r.decided[:4]), int(r.decided[5:7])
            res_checks.append((r.number, (dy - ry) * 12 + (dm - rm)))
    gaps = pd.Series([g for _, g in res_checks], dtype="float")
    # Newer PEPs carry the decision date in the Resolution header itself,
    # `20-Nov-2023 <url>`__ - an independent check on the git-mined date.
    day_checks = []
    for r in df.itertuples():
        m = re.search(r"(\d{1,2}-[A-Z][a-z]{2}-\d{4})", r.resolution or "")
        if m and isinstance(r.decided, str):
            res_day = datetime.strptime(m.group(1), "%d-%b-%Y").date()
            day_checks.append((r.number, (date.fromisoformat(r.decided) - res_day).days))
    day_gaps = pd.Series([g for _, g in day_checks], dtype="float")
    validation = {
        "snapshot_date": snapshot,
        "peps_in_api": int(len(df)),
        "peps_with_git_history": int(len(have)),
        "git_last_status_matches_api": int(len(have) - len(mism)),
        "git_last_status_mismatches": mism[["number", "last_git_status", "status"]].to_dict("records"),
        "post_history_tokens_unparsed": [{"pep": n, "token": t} for n, t in bad_posts],
        "resolution_month_checks": int(len(gaps)),
        "resolution_month_same": int((gaps == 0).sum()),
        "resolution_month_within_1": int((gaps.abs() <= 1).sum()),
        "resolution_month_gap_examples": sorted(res_checks, key=lambda x: -abs(x[1]))[:8],
        "resolution_day_checks": int(len(day_gaps)),
        "resolution_day_abs_median": float(day_gaps.abs().median()) if len(day_gaps) else None,
        "resolution_day_within_7": int((day_gaps.abs() <= 7).sum()),
        "resolution_day_within_30": int((day_gaps.abs() <= 30).sum()),
        "resolution_day_git_later_share": round(float((day_gaps > 0).mean()), 4) if len(day_gaps) else None,
        "resolution_day_gap_examples": sorted(day_checks, key=lambda x: -abs(x[1]))[:8],
        "decided_before_history": int(df["decided_before_history"].sum()),
        "unmatched_version_tokens": df.loc[df["version_tokens_unmatched"].str.len() > 0,
                                           ["number", "python_version", "version_tokens_unmatched", "status"]
                                           ].to_dict("records"),
    }
    return df, validation


def main() -> int:
    df, val = build()
    DERIVED.mkdir(parents=True, exist_ok=True)
    df.to_json(DERIVED / "pep_index.json", orient="records", indent=1, force_ascii=False)
    flat = df.copy()
    for c in ("topics", "authors", "version_tokens_unmatched"):
        flat[c] = flat[c].map("; ".join)
    flat.to_csv(DERIVED / "pep_index.csv", index=False, encoding="utf-8")
    (DERIVED / "validation.json").write_text(json.dumps(val, indent=1, default=str), encoding="utf-8")
    print(f"index: {len(df)} PEPs -> data/derived/pep_index.(json|csv)")
    for k, v in val.items():
        if isinstance(v, list):
            print(f"  {k}: {len(v)} {v[:6]}")
        else:
            print(f"  {k}: {v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
