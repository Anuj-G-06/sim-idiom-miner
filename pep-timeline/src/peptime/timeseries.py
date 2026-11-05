"""Change points and seasonality in PEP activity (plan section C) -> data/derived/timeseries.json.

    uv run python -m peptime.timeseries

Change points: exact optimal partitioning (dynamic programming over all
segmentations, the objective PELT prunes) of monthly counts with a Poisson
segment cost, cost = -2 log-likelihood at the segment MLE, penalty
beta = m * 2 ln(n) per extra segment (m = 0.5, 1, 2 for sensitivity), minimum
segment 12 months. Change points are NOT fitted to events: the nearest
documented event (only events verified against primary sources) and its
distance are listed afterwards, nothing more.

Seasonality: chi-square of month-of-year PEP creations against a uniform
distribution weighted by days in month; STL decomposition of monthly commits
with seasonal strength F_s = max(0, 1 - Var(R) / Var(S + R)) (Wang, Smith &
Hyndman 2006).
"""

from __future__ import annotations

import calendar
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.tsa.seasonal import STL

from peptime.layers import load

ROOT = Path(__file__).resolve().parents[2]
DERIVED = ROOT / "data" / "derived"
MIN_SEG = 12

# Only events verified against primary sources (see the artifact's source list).
EVENTS = [
    ("2018-07-12", "Guido van Rossum's \"Transfer of power\" email"),
    ("2018-12-17", "PEP 8016 (Steering Council model) accepted by core-developer vote"),
    ("2019-02-04", "January 2019 Steering Council election closes (PEP 8100)"),
    ("2019-06-04", "PEP 602 (annual release cycle) created"),
    ("2023-11-20", "PEP 729 (typing governance) resolution"),
]


def seg_cost(s: float, n: int) -> float:
    return 0.0 if s == 0 else -2.0 * (s * math.log(s / n) - s)


def optimal_partition(y: np.ndarray, beta: float, min_seg: int = MIN_SEG) -> list[int]:
    n = len(y)
    cs = np.concatenate([[0.0], np.cumsum(y)])
    F = np.full(n + 1, np.inf)
    F[0] = -beta
    last = np.zeros(n + 1, dtype=int)
    for t in range(min_seg, n + 1):
        best, arg = np.inf, 0
        for s in range(0, t - min_seg + 1):
            if not np.isfinite(F[s]) or (0 < s < min_seg):
                continue
            v = F[s] + seg_cost(cs[t] - cs[s], t - s) + beta
            if v < best:
                best, arg = v, s
        F[t], last[t] = best, arg
    cps, t = [], n
    while t > 0:
        s = last[t]
        if s > 0:
            cps.append(s)
        t = s
    return sorted(cps)


def segments(y: np.ndarray, idx: pd.DatetimeIndex, cps: list[int]) -> list[dict]:
    out, bounds = [], [0, *cps, len(y)]
    for a, b in zip(bounds, bounds[1:]):
        s, L = float(y[a:b].sum()), b - a
        lo = stats.chi2.ppf(0.025, 2 * s) / 2 / L if s > 0 else 0.0
        hi = stats.chi2.ppf(0.975, 2 * s + 2) / 2 / L
        out.append({"start": idx[a].strftime("%Y-%m"), "end": idx[b - 1].strftime("%Y-%m"), "months": int(L),
                    "rate_per_month": round(s / L, 3), "ci95": [round(lo, 3), round(hi, 3)],
                    "per_year": round(12 * s / L, 2)})
    return out


def nearest_event(month: pd.Timestamp) -> dict:
    d = min(EVENTS, key=lambda e: abs((pd.Timestamp(e[0]) - month).days))
    return {"event": d[1], "date": d[0], "months_apart": round((month - pd.Timestamp(d[0])).days / 30.44, 1)}


def analyse(name: str, s: pd.Series) -> dict:
    y = s.to_numpy(dtype=float)
    n = len(y)
    out = {"series": name, "n_months": n, "from": s.index[0].strftime("%Y-%m"), "to": s.index[-1].strftime("%Y-%m"),
           "monthly": [{"m": i.strftime("%Y-%m"), "y": int(v)} for i, v in s.items()], "fits": {}}
    for mult in (0.5, 1.0, 2.0):
        cps = optimal_partition(y, mult * 2 * math.log(n))
        out["fits"][str(mult)] = {
            "penalty": round(mult * 2 * math.log(n), 3),
            "change_points": [{"month": s.index[c].strftime("%Y-%m"), **nearest_event(s.index[c])} for c in cps],
            "segments": segments(y, s.index, cps)}
    return out


def main() -> int:
    df, snap = load()
    months = pd.period_range("2000-07", (snap - pd.offsets.MonthBegin(1)).strftime("%Y-%m"), freq="M").to_timestamp()
    created = df.loc[df["created"] >= "2000-07-01", "created"].dt.to_period("M").dt.to_timestamp().value_counts()
    s_created = created.reindex(months, fill_value=0).sort_index()

    commits = pd.DataFrame(json.loads((DERIVED / "commits.json").read_text(encoding="utf-8")))
    commits = commits[~commits["merge"]]
    cm = pd.to_datetime(commits["authored"]).dt.tz_localize(None).dt.to_period("M").dt.to_timestamp().value_counts()
    s_commits = cm.reindex(months, fill_value=0).sort_index()
    sc = commits[commits["status_changes"].map(len) > 0]
    scm = pd.to_datetime(sc["authored"]).dt.tz_localize(None).dt.to_period("M").dt.to_timestamp().value_counts()
    s_status = scm.reindex(months, fill_value=0).sort_index()

    # month-of-year seasonality of PEP creation, complete years 2001-2025
    full = df[(df["year"] >= 2001) & (df["year"] <= 2025)]
    obs = full["created"].dt.month.value_counts().reindex(range(1, 13), fill_value=0)
    days = np.array([sum(calendar.monthrange(y, m)[1] for y in range(2001, 2026)) for m in range(1, 13)], dtype=float)
    exp = days / days.sum() * obs.sum()
    chi2, p = stats.chisquare(obs.to_numpy(), exp)
    resid = (obs.to_numpy() - exp) / np.sqrt(exp)

    stl = STL(s_commits.astype(float), period=12, robust=True).fit()
    fs = max(0.0, 1 - float(np.var(stl.resid)) / float(np.var(stl.seasonal + stl.resid)))

    out = {
        "created": analyse("PEPs created per month", s_created),
        "commits": analyse("non-merge commits to python/peps per month", s_commits),
        "status_commits": analyse("status-changing commits per month", s_status),
        "seasonality_created": {"observed": [int(v) for v in obs], "expected": [round(float(v), 2) for v in exp],
                                "std_residual": [round(float(v), 2) for v in resid],
                                "chi2": round(float(chi2), 3), "df": 11, "p": float(p)},
        "stl_commits": {"seasonal_strength": round(fs, 3),
                        "seasonal_by_month": [round(float(v), 2) for v in
                                              pd.Series(stl.seasonal.values, index=s_commits.index).groupby(s_commits.index.month).mean()]},
        "events": [{"date": d, "event": e} for d, e in EVENTS],
    }
    (DERIVED / "timeseries.json").write_text(json.dumps(out, indent=1, default=int), encoding="utf-8")
    for key in ("created", "commits", "status_commits"):
        for mult, fit in out[key]["fits"].items():
            print(f"{key:15s} x{mult}: cps={[c['month'] for c in fit['change_points']]} "
                  f"rates/yr={[sg['per_year'] for sg in fit['segments']]}")
    print("created seasonality chi2:", out["seasonality_created"]["chi2"], "p=", out["seasonality_created"]["p"],
          "std resid:", out["seasonality_created"]["std_residual"])
    print("STL seasonal strength (commits):", out["stl_commits"]["seasonal_strength"])
    for c in out["created"]["fits"]["1.0"]["change_points"]:
        print("  created cp", c)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
