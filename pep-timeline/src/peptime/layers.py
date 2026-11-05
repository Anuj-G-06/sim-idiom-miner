"""Trend layers over the canonical index -> data/derived/layers.json.

    uv run python -m peptime.layers

Each function computes one layer the artifact draws. Nothing here is typed by
hand: every figure on the page is read from this file, and this file is a pure
function of data/raw/ plus the git history.

Conventions
-----------
* "Standards Track" (ST) PEPs are the ones that change Python or its
  ecosystem; lifecycle and outcome layers are restricted to them.
* shipped = ST, the listed release actually happened, and the PEP is Final /
  Accepted / Provisional, or Superseded after having been accepted.
* decided = first git transition into Accepted, Provisional, Final, Rejected,
  Withdrawn or Superseded. Deferred is a pause, not a decision.
* Open PEPs are right-censored at the snapshot date in survival estimates,
  never dropped - dropping them would bias durations short.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

import numpy as np
import pandas as pd
from statsmodels.duration.survfunc import SurvfuncRight

from peptime.releases import cross_check, feature_releases

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
DERIVED = ROOT / "data" / "derived"

GROUP_ORDER = ["Final / Active", "Accepted (not yet Final)", "Superseded", "Rejected",
               "Withdrawn", "Deferred", "Draft (open)"]
DECIDED_STATES = {"Accepted", "Provisional", "Final", "Rejected", "Withdrawn", "Superseded"}
ACCEPTED_STATES = {"Accepted", "Provisional", "Final", "Superseded"}
YEAR = 365.25

_RST = re.compile(r"``|\\(?=[*_`])")


def clean_title(t: str) -> str:
    return _RST.sub("", t).strip()


def load() -> tuple[pd.DataFrame, pd.Timestamp]:
    df = pd.read_json(DERIVED / "pep_index.json", dtype=False)
    for c in ("created", "first_post", "last_post", "entered_repo", "decided", "accepted",
              "final", "rejected", "withdrawn", "first_deferred", "ship_date"):
        df[c] = pd.to_datetime(df[c], errors="coerce")
    val = json.loads((DERIVED / "validation.json").read_text(encoding="utf-8"))
    snap = pd.Timestamp(val["snapshot_date"])
    df["title"] = df["title"].map(clean_title)
    df["year"] = df["created"].dt.year
    st = df["type"].eq("Standards Track")
    ever_acc = df["status_path"].str.contains("Accepted|Final|Provisional", na=False)
    df["shipped"] = st & df["ship_state"].eq("actual") & (
        df["status"].isin(["Final", "Accepted", "Provisional"]) | (df["status"].eq("Superseded") & ever_acc))
    df["open"] = df["status"].isin(["Draft", "Deferred"])
    return df, snap


def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float | None, float | None]:
    if n == 0:
        return None, None
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return round(centre - half, 4), round(centre + half, 4)


def q(s: pd.Series, p: float) -> float | None:
    s = s.dropna()
    return round(float(s.quantile(p)), 3) if len(s) else None


# ---------------------------------------------------------------- overview
def yearly(df: pd.DataFrame, snap: pd.Timestamp) -> list[dict]:
    t = pd.crosstab(df["year"], df["outcome_group"]).reindex(columns=GROUP_ORDER, fill_value=0)
    t = t.reindex(range(int(df["year"].min()), snap.year + 1), fill_value=0)
    out = []
    for y, row in t.iterrows():
        rec = {"year": int(y), **{g: int(row[g]) for g in GROUP_ORDER}}
        rec["total"] = int(row.sum())
        sub = df[df["year"] == y]
        rec["by_type"] = {k: int(v) for k, v in sub["type"].value_counts().items()}
        rec["partial"] = bool(y == snap.year)
        out.append(rec)
    return out


def releases_layer(df: pd.DataFrame) -> list[dict]:
    rows = feature_releases()
    checks = {c["version"]: c for c in cross_check(rows)}
    shipped = df[df["shipped"]]
    out = []
    actual_sorted = sorted((r for r in rows if r["release_state"] == "actual"),
                           key=lambda r: r["release_date"])
    order = {r["version"]: i for i, r in enumerate(actual_sorted)}
    for r in rows:
        v = r["version"]
        sub = shipped[shipped["ship_version"] == v]
        targeted_open = df[(df["ship_version"] == v) & df["open"]]
        lag = (sub["ship_date"] - sub["created"]).dt.days / YEAR
        rec = {
            "version": v,
            "release_date": r["release_date"],
            "state": r["release_state"],
            "feature_freeze": r["feature_freeze"],
            "start_of_development": r["start_of_development"],
            "schedule_pep": r["schedule_pep"],
            "release_manager": r["release_manager"],
            "n_shipped": int(len(sub)),
            "n_shipped_typing": int(sub["topics"].map(lambda t: "typing" in t).sum()),
            "shipped_peps": sorted(int(n) for n in sub["number"]),
            "n_targeting_open": int(len(targeted_open)),
            "n_targeting_accepted_unshipped": int(((df["ship_version"] == v) & df["status"].isin(["Accepted", "Provisional"]) & ~df["shipped"]).sum()),
            "median_created_to_ship_years": q(lag, 0.5),
            "crosscheck": checks[v]["disagreements"],
            "sources_compared": checks[v]["sources_compared"],
        }
        if r["release_state"] == "actual" and order.get(v, 0) > 0:
            p = actual_sorted[order[v] - 1]
            rec["days_since_previous_release"] = int((pd.Timestamp(r["release_date"]) - pd.Timestamp(p["release_date"])).days)
            rec["previous_release"] = p["version"]
        if r["start_of_development"] and r["release_date"]:
            rec["dev_cycle_days"] = int((pd.Timestamp(r["release_date"]) - pd.Timestamp(r["start_of_development"])).days)
        if r["feature_freeze"] and r["release_date"]:
            rec["freeze_to_release_days"] = int((pd.Timestamp(r["release_date"]) - pd.Timestamp(r["feature_freeze"])).days)
        out.append(rec)
    return out


# --------------------------------------------------------------- lifecycle
def lifecycle(df: pd.DataFrame, snap: pd.Timestamp) -> dict:
    st = df[df["type"].eq("Standards Track") & ~df["decided_before_history"]].copy()
    st["t_decide"] = (st["decided"] - st["created"]).dt.days / YEAR
    st["event"] = st["decided"].notna()
    st.loc[~st["event"], "t_decide"] = (snap - st.loc[~st["event"], "created"]).dt.days / YEAR

    def km(sub: pd.DataFrame) -> list[dict]:
        if len(sub) < 5:
            return []
        sf = SurvfuncRight(sub["t_decide"].clip(lower=1e-6).to_numpy(), sub["event"].astype(int).to_numpy())
        se = sf.surv_prob_se
        pts = [{"t": 0.0, "s": 1.0, "lo": 1.0, "hi": 1.0, "at_risk": int(len(sub))}]
        for t, s, e, n in zip(sf.surv_times, sf.surv_prob, se, sf.n_risk):
            pts.append({"t": round(float(t), 4), "s": round(float(s), 4),
                        "lo": round(max(0.0, float(s - 1.96 * e)), 4),
                        "hi": round(min(1.0, float(s + 1.96 * e)), 4), "at_risk": int(n)})
        return pts

    def km_median(sub: pd.DataFrame) -> float | None:
        if len(sub) < 5:
            return None
        sf = SurvfuncRight(sub["t_decide"].clip(lower=1e-6).to_numpy(), sub["event"].astype(int).to_numpy())
        below = np.where(sf.surv_prob <= 0.5)[0]
        return round(float(sf.surv_times[below[0]]), 3) if len(below) else None

    cohorts = {"2000-2006": (2000, 2006), "2007-2012": (2007, 2012), "2013-2018": (2013, 2018), "2019-2026": (2019, 2026)}
    km_curves, km_medians = {}, {}
    for name, (a, b) in cohorts.items():
        sub = st[(st["year"] >= a) & (st["year"] <= b)]
        km_curves[name] = km(sub)
        km_medians[name] = {"median_years": km_median(sub), "n": int(len(sub)),
                            "events": int(sub["event"].sum()), "censored": int((~sub["event"]).sum())}

    shipped = df[df["shipped"]].copy()
    shipped["created_to_accepted"] = (shipped["accepted"] - shipped["created"]).dt.days / YEAR
    shipped["accepted_to_ship"] = (shipped["ship_date"] - shipped["accepted"]).dt.days / YEAR
    shipped["created_to_ship"] = (shipped["ship_date"] - shipped["created"]).dt.days / YEAR
    shipped["ship_to_final"] = (shipped["final"] - shipped["ship_date"]).dt.days / YEAR
    stage = {}
    for col in ("created_to_accepted", "accepted_to_ship", "created_to_ship", "ship_to_final"):
        s = shipped[col]
        stage[col] = {"n": int(s.notna().sum()), "p10": q(s, .1), "p25": q(s, .25), "median": q(s, .5),
                      "p75": q(s, .75), "p90": q(s, .9)}
    per_year = []
    for y, sub in st.groupby("year"):
        dec = sub[sub["event"]]
        sh = shipped[shipped["year"] == y]
        per_year.append({"year": int(y), "n_st": int(len(sub)), "n_decided": int(len(dec)),
                         "median_created_to_decided": q(dec["t_decide"], .5),
                         "n_shipped": int(len(sh)), "median_created_to_ship": q(sh["created_to_ship"], .5)})
    scatter = [{"n": int(r.number), "created": r.created.date().isoformat(), "t": round(float(r.t_decide), 3),
                "event": bool(r.event), "as": r.decided_as if isinstance(r.decided_as, str) else None}
               for r in st.itertuples()]
    return {"km": km_curves, "km_medians": km_medians, "stages_shipped": stage,
            "per_year": per_year, "decision_scatter": scatter,
            "n_decided_before_history_excluded": int(df["decided_before_history"].sum())}


# ---------------------------------------------------------------- outcomes
def outcomes(df: pd.DataFrame, bins: list[tuple[int, int]]) -> list[dict]:
    st = df[df["type"].eq("Standards Track")]
    out = []
    for a, b in bins:
        sub = st[(st["year"] >= a) & (st["year"] <= b)]
        decided = sub[~sub["open"]]
        ever_acc = decided["status"].isin(["Final", "Accepted", "Provisional"]) | (
            decided["status"].eq("Superseded") & decided["status_path"].str.contains("Accepted|Final", na=False))
        k, n = int(ever_acc.sum()), int(len(decided))
        lo, hi = wilson(k, n)
        out.append({"cohort": f"{a}-{b}" if a != b else str(a), "start": a, "end": b, "n": int(len(sub)),
                    "decided": n, "accepted": k,
                    "rejected": int(decided["status"].eq("Rejected").sum()),
                    "withdrawn": int(decided["status"].eq("Withdrawn").sum()),
                    "superseded_never_accepted": int((decided["status"].eq("Superseded") & ~ever_acc).sum()),
                    "open": int(sub["open"].sum()),
                    "acceptance_rate": round(k / n, 4) if n else None, "ci_lo": lo, "ci_hi": hi})
    return out


# ---------------------------------------------------- topics/venues/authors
def topics_layer(df: pd.DataFrame) -> dict:
    ex = df.explode("topics").reset_index(drop=True)
    tagged = ex[ex["topics"].notna() & (ex["topics"] != "")]
    per_year = pd.crosstab(tagged["year"], tagged["topics"])
    return {
        "coverage": {"tagged_peps": int(df["topics"].map(len).gt(0).sum()), "total": int(len(df))},
        "totals": {k: int(v) for k, v in tagged["topics"].value_counts().items()},
        "per_year": [{"year": int(y), **{k: int(v) for k, v in row.items()}} for y, row in per_year.iterrows()],
    }


def venues_layer(df: pd.DataFrame) -> dict:
    rec = df[df["venue"] != "not recorded"]
    t = pd.crosstab(rec["year"], rec["venue"])
    return {
        "coverage": {"recorded": int(len(rec)), "total": int(len(df))},
        "per_year": [{"year": int(y), **{k: int(v) for k, v in row.items()}} for y, row in t.iterrows()],
        "first_discourse_pep": (lambda s: {"number": int(s.iloc[0]["number"]), "created": s.iloc[0]["created"].date().isoformat()})(
            df[df["venue"] == "discuss.python.org"].sort_values("created")),
    }


def posting_venues() -> dict:
    """Where PEPs were POSTED, by the date of each posting.

    Newer Post-History headers link every date to its thread, which dates the
    venue per posting. The `Discussions-To` header cannot do this: it is
    rewritten over a PEP's life (PEP 458, created 2013, now points at
    discuss.python.org), so it records the current venue, not the historical one.
    """
    api = json.loads((RAW / "peps.json").read_text(encoding="utf-8"))
    link = re.compile(r"(\d{1,2}-[A-Z][a-z]{2}-\d{4})\s*<([^>]+)>")
    any_date = re.compile(r"\b\d{1,2}-[A-Z][a-z]{2}-\d{4}\b")
    rows, total = [], 0
    for v in api.values():
        ph = v.get("post_history") or ""
        total += len(set(any_date.findall(ph)))
        for d, u in link.findall(ph):
            host = re.sub(r"^https?://(www\.)?", "", u.strip()).split("/")[0]
            rows.append({"year": pd.Timestamp(pd.to_datetime(d, format="%d-%b-%Y")).year, "host": host})
    t = pd.crosstab(pd.DataFrame(rows)["year"], pd.DataFrame(rows)["host"])
    return {"linked_postings": len(rows), "all_postings": total,
            "per_year": [{"year": int(y), **{k: int(c) for k, c in r.items()}} for y, r in t.iterrows()],
            "hosts": {k: int(c) for k, c in pd.DataFrame(rows)["host"].value_counts().items()}}


def posts_layer(df: pd.DataFrame) -> list[dict]:
    out = []
    for y, sub in df.groupby("year"):
        out.append({"year": int(y), "n": int(len(sub)), "with_posts": int((sub["n_posts"] > 0).sum()),
                    "median_posts": q(sub.loc[sub["n_posts"] > 0, "n_posts"], .5),
                    "mean_posts": round(float(sub.loc[sub["n_posts"] > 0, "n_posts"].mean()), 3) if (sub["n_posts"] > 0).any() else None})
    return out


def authors_layer(df: pd.DataFrame) -> dict:
    ex = df.explode("authors").dropna(subset=["authors"]).reset_index(drop=True)
    first_year = ex.groupby("authors")["year"].min()
    per_year = []
    for y, sub in ex.groupby("year"):
        people = set(sub["authors"])
        per_year.append({"year": int(y), "unique_authors": len(people),
                         "new_authors": int(sum(1 for a in people if first_year[a] == y)),
                         "median_authors_per_pep": q(df.loc[df["year"] == y, "n_authors"], .5),
                         "mean_authors_per_pep": round(float(df.loc[df["year"] == y, "n_authors"].mean()), 3)})
    top = ex["authors"].value_counts().head(15)
    top10 = set(ex["authors"].value_counts().head(10).index)
    eras = []
    for a, b in [(1996, 2006), (2007, 2012), (2013, 2018), (2019, 2026)]:
        sub = df[(df["year"] >= a) & (df["year"] <= b)]
        share = sub["authors"].map(lambda xs: bool(set(xs) & top10)).mean()
        eras.append({"era": f"{a}-{b}", "n": int(len(sub)), "share_with_alltime_top10_author": round(float(share), 4)})
    return {"per_year": per_year,
            "top": [{"author": k, "peps": int(v), "first": int(first_year[k]),
                     "last": int(ex.loc[ex["authors"] == k, "year"].max())} for k, v in top.items()],
            "total_distinct_authors": int(ex["authors"].nunique()),
            "top10_share_by_era": eras}


def retarget_layer(df: pd.DataFrame) -> dict:
    st = df[df["type"].eq("Standards Track")]
    shipped = df[df["shipped"]]
    examples = shipped[shipped["n_retargets"] > 0].sort_values("n_retargets", ascending=False).head(12)
    return {"distribution": {int(k): int(v) for k, v in df["n_retargets"].value_counts().sort_index().items()},
            "st_retargeted": int((st["n_retargets"] > 0).sum()), "st_total": int(len(st)),
            "shipped_retargeted": int((shipped["n_retargets"] > 0).sum()), "shipped_total": int(len(shipped)),
            "examples": [{"n": int(r.number), "title": r.title, "path": r.version_path, "shipped_in": r.ship_version}
                         for r in examples.itertuples()]}


def pep_rows(df: pd.DataFrame) -> list[dict]:
    def d(x):
        return x.date().isoformat() if pd.notna(x) else None
    return [{"n": int(r.number), "t": r.title, "type": r.type, "status": r.status, "g": r.outcome_group,
             "created": d(r.created), "decided": d(r.decided), "accepted": d(r.accepted), "final": d(r.final),
             "ship": d(r.ship_date) if r.shipped else None, "sv": r.ship_version if r.shipped else None,
             "pv": r.python_version, "posts": int(r.n_posts), "topics": list(r.topics), "venue": r.venue,
             "authors": list(r.authors), "retargets": int(r.n_retargets), "path": r.status_path}
            for r in df.itertuples()]


def kpis(df: pd.DataFrame, snap: pd.Timestamp, lc: dict, oc_all: dict) -> dict:
    st = df[df["type"].eq("Standards Track")]
    return {
        "snapshot": snap.date().isoformat(),
        "total": int(len(df)),
        "by_type": {k: int(v) for k, v in df["type"].value_counts().items()},
        "by_status": {k: int(v) for k, v in df["status"].value_counts().items()},
        "st_total": int(len(st)),
        "shipped": int(df["shipped"].sum()),
        "open_draft": int(df["status"].eq("Draft").sum()),
        "open_deferred": int(df["status"].eq("Deferred").sum()),
        "first_created": df["created"].min().date().isoformat(),
        "last_created": df["created"].max().date().isoformat(),
        "created_this_year": int((df["year"] == snap.year).sum()),
        "peak_year": (lambda s: {"year": int(s.idxmax()), "n": int(s.max())})(
            df[df["year"] < snap.year].groupby("year").size()),
        "created_to_ship_median_years": lc["stages_shipped"]["created_to_ship"]["median"],
        "created_to_ship_p10": lc["stages_shipped"]["created_to_ship"]["p10"],
        "created_to_ship_p90": lc["stages_shipped"]["created_to_ship"]["p90"],
        "st_acceptance_all_decided": oc_all,
        "distinct_authors": int(df.explode("authors")["authors"].nunique()),
    }


def main() -> int:
    df, snap = load()
    lc = lifecycle(df, snap)
    all_decided = outcomes(df, [(1996, snap.year)])[0]
    layers = {
        "kpis": kpis(df, snap, lc, all_decided),
        "yearly": yearly(df, snap),
        "releases": releases_layer(df),
        "lifecycle": lc,
        "outcomes_by_cohort": outcomes(df, [(2000, 2002), (2003, 2005), (2006, 2008), (2009, 2011), (2012, 2014),
                                            (2015, 2017), (2018, 2020), (2021, 2023), (2024, 2026)]),
        "outcomes_by_year": outcomes(df, [(y, y) for y in range(2000, snap.year + 1)]),
        "topics": topics_layer(df),
        "venues": venues_layer(df),
        "posting_venues": posting_venues(),
        "posts": posts_layer(df),
        "authors": authors_layer(df),
        "retargets": retarget_layer(df),
        "peps": pep_rows(df),
    }
    (DERIVED / "layers.json").write_text(json.dumps(layers, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
    k = layers["kpis"]
    print(json.dumps({x: k[x] for x in k if x != "by_status"}, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
