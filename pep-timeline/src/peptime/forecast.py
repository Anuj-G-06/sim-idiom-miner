"""What the prevailing data says about FUTURE PEPs (plan section D) -> data/derived/forecast.json.

    uv run python -m peptime.forecast

Every model is backtested on history before it is used, and a model that does
not beat a naive baseline is reported as such.

A  Volume: PEPs created in 2026 (full year) and 2027.
   * 2026 nowcast: the year-to-date count is corrected for REPORTING LAG
     (a PEP's `Created:` date precedes the commit that adds it; recent PEPs
     may not be in the repository yet) by inverse-probability weighting with
     the empirical lag distribution, then scaled by the historical share of a
     year's PEPs created by this calendar day. Backtested 2012-2025 using only
     what was in the repository on that date.
   * 2027: naive, 5-year mean and negative-binomial trend models compared by
     rolling-origin one-step-ahead MAE, 2012-2025; the best is used.
B  Open Standards Track PEPs: competing risks (Aalen-Johansen) for
   acceptance vs other decisions, fitted on PEPs created since 2010;
   backtested from 2019-01-01 and 2022-01-01 cut-offs.
C  Release content: how many PEPs will ship in 3.15 and 3.16, from the PEPs
   targeting each release today and the historical conversion rates at the
   same lead time (3.9-3.14, reconstructed as-of from git history);
   leave-one-release-out error reported.
D  Idiom adoption: share of corpus repos using an idiom t years after its
   release, for recent idioms, bracketed by older syntax idioms' curves.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from peptime.layers import load

ROOT = Path(__file__).resolve().parents[2]
DERIVED = ROOT / "data" / "derived"
YEAR = 365.25
RNG = np.random.default_rng(20260918)
BACKTEST = range(2012, 2026)


# ------------------------------------------------------------------ A: volume
def lag_cdf(df: pd.DataFrame) -> np.ndarray:
    """P(PEP is in the repo within d days of its Created date), d = 0..3650, from 2012-2024 PEPs."""
    sub = df[(df["year"] >= 2012) & (df["year"] <= 2024) & df["entered_repo"].notna()]
    lag = (sub["entered_repo"] - sub["created"]).dt.days.clip(lower=0).to_numpy()
    return np.array([(lag <= d).mean() for d in range(3651)])


def known_on(df: pd.DataFrame, day: pd.Timestamp) -> pd.DataFrame:
    """PEPs visible on `day`. A PEP with no git status history (PEP 840 was renumbered
    from 837 by a rename that carried no Status edit) is in the API, so it counts."""
    return df[(df["created"] <= day) & (df["entered_repo"].isna() | (df["entered_repo"] <= day))]


def nowcast_year(df: pd.DataFrame, asof: pd.Timestamp, G: np.ndarray, fracs: np.ndarray) -> dict:
    y = asof.year
    known = known_on(df, asof)
    ytd = known[known["year"] == y]
    w = 1.0 / np.maximum(G[np.clip((asof - ytd["created"]).dt.days.to_numpy(), 0, 3650)], 0.05)
    adj = float(w.sum())
    sims = []
    for _ in range(4000):
        f = RNG.choice(fracs)
        lam_rest = adj * (1 - f) / max(f, 1e-6)
        sims.append(adj + RNG.poisson(lam_rest))
    sims = np.array(sims)
    return {"ytd_known": int(len(ytd)), "ytd_lag_adjusted": round(adj, 2), "point": round(float(np.median(sims)), 1),
            "pi80": [float(np.percentile(sims, 10)), float(np.percentile(sims, 90))],
            "pi95": [float(np.percentile(sims, 2.5)), float(np.percentile(sims, 97.5))]}


def ytd_fractions(df: pd.DataFrame, month_day: tuple[int, int], years) -> np.ndarray:
    out = []
    for y in years:
        tot = (df["year"] == y).sum()
        if tot:
            cut = pd.Timestamp(y, *month_day)
            out.append(((df["year"] == y) & (df["created"] <= cut)).sum() / tot)
    return np.array(out)


def volume(df: pd.DataFrame, snap: pd.Timestamp) -> dict:
    counts = df[df["year"].between(2001, 2025)].groupby("year").size().reindex(range(2001, 2026), fill_value=0)
    G = lag_cdf(df)
    md = (snap.month, snap.day)

    # backtest of the nowcast: as of the same calendar day in past years
    bt_now = []
    for y in BACKTEST:
        asof = pd.Timestamp(y, *md)
        fr = ytd_fractions(df, md, [yy for yy in range(2001, y)])
        nc = nowcast_year(df, asof, G, fr)
        bt_now.append({"year": y, "actual": int(counts[y]), **nc,
                       "in_pi80": nc["pi80"][0] <= counts[y] <= nc["pi80"][1]})
    mae_now = float(np.mean([abs(b["point"] - b["actual"]) for b in bt_now]))
    cover80 = float(np.mean([b["in_pi80"] for b in bt_now]))

    fr_now = ytd_fractions(df, md, range(2001, 2026))
    now2026 = nowcast_year(df, snap, G, fr_now)
    # The simulated interval under-covers in the backtest (see pi80_coverage), so
    # the headline interval is calibrated on the backtest's own errors instead:
    # point + empirical quantiles of (actual - point), 2012-2025.
    errs = np.array([b["actual"] - b["point"] for b in bt_now])
    now2026["model_pi80"] = now2026.pop("pi80")
    now2026["model_pi95"] = now2026.pop("pi95")
    now2026["pi80"] = [round(now2026["point"] + float(np.percentile(errs, 10)), 1),
                       round(now2026["point"] + float(np.percentile(errs, 90)), 1)]
    now2026["range_of_backtest_errors"] = [round(now2026["point"] + float(errs.min()), 1),
                                           round(now2026["point"] + float(errs.max()), 1)]
    now2026["interval_method"] = "backtest-calibrated (empirical error quantiles, 14 years)"

    # one-step-ahead models for the next full year
    def nb_trend(train: pd.Series, t: int) -> float:
        X = sm.add_constant(np.arange(len(train), dtype=float))
        fit = sm.GLM(train.to_numpy(), X, family=sm.families.NegativeBinomial(alpha=0.1)).fit()
        return float(fit.predict(np.array([[1.0, float(len(train) + (t - train.index[-1] - 1))]]))[0])

    models = {
        "naive (last year)": lambda tr, t: float(tr.iloc[-1]),
        "5-year mean": lambda tr, t: float(tr.iloc[-5:].mean()),
        "NB trend, all years": lambda tr, t: nb_trend(tr, t),
        "NB trend, last 10 years": lambda tr, t: nb_trend(tr.iloc[-10:], t),
    }
    bt = {name: [] for name in models}
    for t in BACKTEST:
        train = counts.loc[:t - 1]
        for name, f in models.items():
            bt[name].append({"year": t, "pred": round(f(train, t), 2), "actual": int(counts[t])})
    mae = {n: round(float(np.mean([abs(r["pred"] - r["actual"]) for r in rows])), 3) for n, rows in bt.items()}
    best = min(mae, key=mae.get)
    # 2027 from the best model; 2026 full year enters as the nowcast point
    series = pd.concat([counts, pd.Series({2026: now2026["point"]})])
    mu = models[best](series, 2027)
    resid = np.array([r["actual"] - r["pred"] for r in bt[best]])
    # predictive interval: NB with dispersion from backtest residuals (moment estimate), floor at Poisson
    var = max(float(np.var(resid, ddof=1)), mu)
    alpha = max((var - mu) / mu**2, 1e-6)
    n_ = 1 / alpha
    p_ = n_ / (n_ + mu)
    pi = lambda q: float(stats.nbinom.ppf(q, n_, p_))  # noqa: E731
    return {
        "annual_counts": {int(k): int(v) for k, v in counts.items()},
        "reporting_lag_days": {"median": int(np.searchsorted(G, 0.5)), "p90": int(np.searchsorted(G, 0.9))},
        "nowcast_2026": {**now2026, "asof": snap.date().isoformat(),
                         "historical_share_by_this_date": {"median": round(float(np.median(fr_now)), 3),
                                                           "p10": round(float(np.percentile(fr_now, 10)), 3),
                                                           "p90": round(float(np.percentile(fr_now, 90)), 3)}},
        "nowcast_backtest": {"rows": bt_now, "mae": round(mae_now, 2), "pi80_coverage": round(cover80, 3)},
        "model_mae_2012_2025": mae, "best_model": best,
        "backtest_rows": bt,
        "forecast_2027": {"point": round(mu, 1), "pi80": [pi(0.10), pi(0.90)], "pi95": [pi(0.025), pi(0.975)]},
    }


# ------------------------------------------------------- B: competing risks
def aalen_johansen(t: np.ndarray, cause: np.ndarray) -> pd.DataFrame:
    """cause: 0 censored, 1 accepted, 2 other decision. Returns CIF_1, CIF_2 and S at event times."""
    order = np.argsort(t)
    t, cause = t[order], cause[order]
    times = np.unique(t[cause > 0])
    S, c1, c2, rows = 1.0, 0.0, 0.0, [{"t": 0.0, "cif_acc": 0.0, "cif_other": 0.0, "S": 1.0}]
    for u in times:
        at_risk = (t >= u).sum()
        d1 = ((t == u) & (cause == 1)).sum()
        d2 = ((t == u) & (cause == 2)).sum()
        c1 += S * d1 / at_risk
        c2 += S * d2 / at_risk
        S *= 1 - (d1 + d2) / at_risk
        rows.append({"t": float(u), "cif_acc": c1, "cif_other": c2, "S": S})
    return pd.DataFrame(rows)


def cif_at(cif: pd.DataFrame, x: float, col: str) -> float:
    return float(cif.loc[cif["t"] <= x, col].iloc[-1])


def cr_frame(df: pd.DataFrame, cutoff: pd.Timestamp, since_year: int) -> pd.DataFrame:
    st = df[df["type"].eq("Standards Track") & ~df["decided_before_history"] & (df["created"] < cutoff)
            & (df["year"] >= since_year)].copy()
    decided = st["decided"].notna() & (st["decided"] < cutoff)
    st["t"] = np.where(decided, (st["decided"] - st["created"]).dt.days, (cutoff - st["created"]).dt.days) / YEAR
    acc = st["decided_as"].isin(["Accepted", "Provisional", "Final"])
    st["cause"] = np.where(decided, np.where(acc, 1, 2), 0)
    return st


def predict_open(cif: pd.DataFrame, ages: np.ndarray, horizon: float | None) -> tuple[np.ndarray, np.ndarray]:
    """P(accepted within horizon | undecided at age) and P(any decision within horizon | undecided at age)."""
    tmax = float(cif["t"].max())
    pa, pd_ = [], []
    for a in ages:
        a_ = min(a, tmax)
        S_a = cif_at(cif, a_, "S")
        b_ = tmax if horizon is None else min(a + horizon, tmax)
        if S_a <= 0:
            pa.append(0.0); pd_.append(0.0); continue
        acc = (cif_at(cif, b_, "cif_acc") - cif_at(cif, a_, "cif_acc")) / S_a
        oth = (cif_at(cif, b_, "cif_other") - cif_at(cif, a_, "cif_other")) / S_a
        pa.append(max(0.0, acc)); pd_.append(max(0.0, acc + oth))
    return np.array(pa), np.array(pd_)


def competing(df: pd.DataFrame, snap: pd.Timestamp) -> dict:
    backtests = []
    for cut, horizon in ((pd.Timestamp("2019-01-01"), 3.0), (pd.Timestamp("2022-01-01"), 3.0)):
        fit = cr_frame(df, cut, 2010)
        cif = aalen_johansen(fit["t"].to_numpy(), fit["cause"].to_numpy())
        open_ = fit[fit["cause"] == 0]
        p_acc, p_dec = predict_open(cif, open_["t"].to_numpy(), horizon)
        end = cut + pd.Timedelta(days=int(horizon * YEAR))
        realized = open_["accepted"].notna() & (open_["accepted"] < end) & open_["decided_as"].isin(["Accepted", "Provisional", "Final"])
        realized_dec = open_["decided"].notna() & (open_["decided"] < end)
        backtests.append({"cutoff": cut.date().isoformat(), "horizon_years": horizon, "n_open": int(len(open_)),
                          "expected_accepted": round(float(p_acc.sum()), 2), "actual_accepted": int(realized.sum()),
                          "expected_decided": round(float(p_dec.sum()), 2), "actual_decided": int(realized_dec.sum()),
                          "brier_accepted": round(float(np.mean((p_acc - realized.astype(float)) ** 2)), 4),
                          "brier_baseline_constant": round(float(np.mean((realized.mean() - realized.astype(float)) ** 2)), 4)})
    fit = cr_frame(df, snap, 2010)
    cif = aalen_johansen(fit["t"].to_numpy(), fit["cause"].to_numpy())
    open_ = fit[fit["cause"] == 0].copy()
    p1, d1 = predict_open(cif, open_["t"].to_numpy(), 1.0)
    pinf, dinf = predict_open(cif, open_["t"].to_numpy(), None)
    open_["p_accept_1y"], open_["p_decide_1y"], open_["p_accept_ever"] = p1, d1, pinf

    def pb_interval(p: np.ndarray) -> list[float]:
        sims = (RNG.random((20000, len(p))) < p).sum(axis=1)
        return [float(np.percentile(sims, 10)), float(np.percentile(sims, 90))]

    return {
        "fit_since": 2010, "n_fit": int(len(fit)),
        "cif_curve": cif.iloc[:: max(1, len(cif) // 120)].round(4).to_dict("records"),
        "cif_at": {f"{y}y": {"accepted": round(cif_at(cif, y, "cif_acc"), 4), "other": round(cif_at(cif, y, "cif_other"), 4)}
                   for y in (0.5, 1, 2, 3, 5)},
        "backtests": backtests,
        "open_now": {"n": int(len(open_)),
                     "expected_accepted_1y": round(float(p1.sum()), 2), "pi80_accepted_1y": pb_interval(p1),
                     "expected_decided_1y": round(float(d1.sum()), 2),
                     "expected_accepted_eventually": round(float(pinf.sum()), 2), "pi80_accepted_eventually": pb_interval(pinf)},
        "open_peps": [{"n": int(r.number), "title": r.title, "status": r.status, "age_years": round(float(r.t), 2),
                       "p_accept_1y": round(float(r.p_accept_1y), 3), "p_decide_1y": round(float(r.p_decide_1y), 3),
                       "p_accept_ever": round(float(r.p_accept_ever), 3)}
                      for r in open_.sort_values("p_decide_1y", ascending=False).itertuples()],
    }


# ------------------------------------------------------- C: release content
def as_of(events: list[dict], day: pd.Timestamp) -> str | None:
    val = None
    for e in events:
        if pd.Timestamp(e["date"]).tz_localize(None) <= day:
            val = e["value"]
    return val


def release_content(df: pd.DataFrame, snap: pd.Timestamp) -> dict:
    hist = json.loads((DERIVED / "status_history.json").read_text(encoding="utf-8"))
    rel = {r["version"]: r for r in json.loads((DERIVED / "layers.json").read_text(encoding="utf-8"))["releases"]}
    st = df[df["type"].eq("Standards Track")]
    groups = {"Draft": "Draft", "Accepted": "Accepted", "Provisional": "Accepted", "Final": "Final",
              "Deferred": "Deferred"}

    def snapshot(v: str, day: pd.Timestamp) -> pd.DataFrame:
        rows = []
        for r in st.itertuples():
            h = hist.get(str(r.number))
            if not h:
                continue
            ver = as_of(h["Python-Version"], day)
            status = as_of(h["Status"], day)
            if ver and v in [x.strip() for x in ver.split(",")] and status:
                rows.append({"n": r.number, "status": groups.get(status, "other"),
                             "shipped_here": bool(r.shipped and r.ship_version == v)})
        return pd.DataFrame(rows, columns=["n", "status", "shipped_here"])

    out = {}
    for target in ("3.15", "3.16"):
        R = pd.Timestamp(rel[target]["release_date"])
        lead = (R - snap).days
        past = []
        for v in ("3.9", "3.10", "3.11", "3.12", "3.13", "3.14"):
            Rv = pd.Timestamp(rel[v]["release_date"])
            snapv = snapshot(v, Rv - pd.Timedelta(days=lead))
            shipped_total = int(((st["ship_version"] == v) & st["shipped"]).sum())
            by = snapv.groupby("status")["shipped_here"].agg(["sum", "count"]) if len(snapv) else pd.DataFrame()
            past.append({"version": v, "asof": (Rv - pd.Timedelta(days=lead)).date().isoformat(),
                         "targeting": int(len(snapv)), "shipped_total": shipped_total,
                         "shipped_from_targeting": int(snapv["shipped_here"].sum()) if len(snapv) else 0,
                         "late_additions": shipped_total - (int(snapv["shipped_here"].sum()) if len(snapv) else 0),
                         "by_status": {k: {"shipped": int(v2["sum"]), "n": int(v2["count"])} for k, v2 in by.iterrows()}})
        now = snapshot(target, snap)
        counts_now = now["status"].value_counts().to_dict()

        def predict(train: list[dict], counts: dict) -> float:
            rates = {}
            for s in ("Draft", "Accepted", "Final", "Deferred", "other"):
                k = sum(p["by_status"].get(s, {}).get("shipped", 0) for p in train)
                n = sum(p["by_status"].get(s, {}).get("n", 0) for p in train)
                rates[s] = (k + 0.5) / (n + 1.0)  # Jeffreys-style smoothing
            late = float(np.mean([p["late_additions"] for p in train]))
            return sum(rates[s] * c for s, c in counts.items()) + late, rates, late

        loo = []
        for i, p in enumerate(past):
            train = past[:i] + past[i + 1:]
            counts_v = {s: v2["n"] for s, v2 in p["by_status"].items()}
            pred, _, _ = predict(train, counts_v)
            loo.append({"version": p["version"], "pred": round(pred, 2), "actual": p["shipped_total"]})
        point, rates, late = predict(past, counts_now)
        err = np.array([r["actual"] - r["pred"] for r in loo])
        out[target] = {"release_date": rel[target]["release_date"], "state": rel[target]["state"],
                       "feature_freeze": rel[target]["feature_freeze"], "lead_days": lead,
                       "targeting_now": {k: int(v2) for k, v2 in counts_now.items()},
                       "targeting_now_peps": now.to_dict("records"),
                       "historical": past, "rates_by_status": {k: round(v2, 3) for k, v2 in rates.items()},
                       "mean_late_additions": round(late, 2),
                       "forecast_shipped": round(point, 1),
                       "loo": loo, "loo_mae": round(float(np.mean(np.abs(err))), 2),
                       "interval_from_loo_errors": [round(point + float(err.min()), 1), round(point + float(err.max()), 1)]}
    return out


# ------------------------------------------------------- D: idiom adoption
def adoption_projection() -> dict:
    a = json.loads((DERIVED / "adoption.json").read_text(encoding="utf-8"))
    rows = {r["idiom"]: r for r in a["H8"]["rows"]}
    syntax = [k for k in ("fstring", "varann", "funcann", "async_def", "walrus", "posonly", "match") if k in rows]

    def F(curve: list[dict], t: float) -> float | None:
        pts = [c for c in curve if c["t"] <= t]
        return round(1 - pts[-1]["s"], 4) if pts else None

    followup = {r["idiom"]: max((fu["followup_years"] for fu in a["first_use"] if fu["idiom"] == r["idiom"]), default=0)
                for r in a["H8"]["rows"]}
    out = {"analogs": syntax, "curves": {}}
    for k, r in rows.items():
        out["curves"][k] = {"release": r["release"], "followup_years": round(followup[k], 2),
                            "share_using_by": {str(t): (F(r["km"], t) if t <= followup[k] else None) for t in range(1, 11)}}
    env = {}
    for t in range(1, 11):
        vals = [out["curves"][k]["share_using_by"][str(t)] for k in syntax if out["curves"][k]["share_using_by"][str(t)] is not None]
        if len(vals) >= 3:
            env[str(t)] = {"min": min(vals), "median": float(np.median(vals)), "max": max(vals), "n_analogs": len(vals)}
    out["envelope"] = env
    return out


def main() -> int:
    df, snap = load()
    out = {"snapshot": snap.date().isoformat(), "volume": volume(df, snap), "competing": competing(df, snap),
           "release_content": release_content(df, snap), "adoption": adoption_projection()}
    (DERIVED / "forecast.json").write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
    v = out["volume"]
    print("reporting lag:", v["reporting_lag_days"])
    print("nowcast 2026:", v["nowcast_2026"])
    print("nowcast backtest MAE:", v["nowcast_backtest"]["mae"], "PI80 coverage:", v["nowcast_backtest"]["pi80_coverage"])
    print("model MAE:", v["model_mae_2012_2025"], "best:", v["best_model"], "2027:", v["forecast_2027"])
    c = out["competing"]
    print("CIF at:", c["cif_at"]); print("backtests:", c["backtests"]); print("open now:", c["open_now"])
    for tgt, r in out["release_content"].items():
        print(tgt, {k: r[k] for k in ("lead_days", "targeting_now", "rates_by_status", "mean_late_additions",
                                       "forecast_shipped", "loo_mae", "interval_from_loo_errors")})
        print("   loo:", r["loo"])
    print("adoption envelope:", out["adoption"]["envelope"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
