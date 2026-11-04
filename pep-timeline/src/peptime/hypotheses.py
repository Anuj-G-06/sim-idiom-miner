"""Pre-registered hypothesis tests H1-H9 (ANALYSIS_PLAN.md) -> data/derived/hypotheses.json.

    uv run python -m peptime.hypotheses

Every test runs exactly as written in the plan, and its verdict is computed
from the plan's own criterion - no test is dropped or re-specified after
seeing its result. Anything added afterwards is labelled `pre_registered:
False`. Holm's step-down correction is applied across the family of tests
that produce a p-value (H6 is criterion-only: an F1 threshold).
"""

from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats
from statsmodels.duration.survfunc import survdiff

from peptime.layers import load, wilson

ROOT = Path(__file__).resolve().parents[2]
DERIVED = ROOT / "data" / "derived"
REPOS = ROOT / "cache" / "repos"
YEAR = 365.25
ALPHA = 0.05
TRANSFER_OF_POWER = pd.Timestamp("2018-07-12")   # Guido van Rossum, python-committers
FIRST_SC_VOTE_CLOSED = pd.Timestamp("2019-02-04")  # PEP 8100, "January 2019 Steering Council election": voting closed
ERAS = [(2000, 2006), (2007, 2012), (2013, 2018), (2019, 2026)]
NON_SHIPPED_TOP = {"docs", "doc", "scripts", "tools", "tests", "testing", "test", "examples", "example",
                   "benchmarks", "bench", ".github", "ci", "bin", "tasks", "dev", "misc", "changelog.d"}


def holm(pvals: dict[str, float]) -> dict[str, float]:
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    m, out, running = len(items), {}, 0.0
    for i, (k, p) in enumerate(items):
        running = max(running, min(1.0, (m - i) * p))
        out[k] = running
    return out


def sweep_shas() -> set[str]:
    commits = json.loads((DERIVED / "commits.json").read_text(encoding="utf-8"))
    # plan A.6: a sweep records DECISIONS for >= 5 PEPs; Deferred is a pause, not a decision
    dec = {"Accepted", "Provisional", "Final", "Rejected", "Withdrawn", "Superseded"}
    return {c["sha"] for c in commits if sum(1 for s in c["status_changes"] if s["new"] in dec) >= 5}


def decision_shas() -> dict[int, str]:
    hist = json.loads((DERIVED / "status_history.json").read_text(encoding="utf-8"))
    dec = {"Accepted", "Provisional", "Final", "Rejected", "Withdrawn", "Superseded"}
    out = {}
    for pep, f in hist.items():
        for i, e in enumerate(f["Status"]):
            if i > 0 and e["value"] in dec:
                out[int(pep)] = e["sha"]
                break
    return out


def h1(df: pd.DataFrame) -> dict:
    y = df[(df["year"] >= 2001) & (df["year"] <= 2025)].groupby("year").size().reindex(range(2001, 2026), fill_value=0)
    tau, p = stats.kendalltau(y.index, y.values)
    slope, icpt, lo, hi = stats.theilslopes(y.values, y.index)
    X = sm.add_constant((y.index.values - 2001) / 10.0)
    pois = sm.GLM(y.values, X, family=sm.families.Poisson()).fit()
    disp = float(pois.pearson_chi2 / pois.df_resid)
    model = pois
    if disp > 1.5:
        model = sm.GLM(y.values, X, family=sm.families.NegativeBinomial(alpha=1.0 / max(np.mean(y.values), 1))).fit()
    b, se = float(model.params[1]), float(model.bse[1])
    return {"test": "Mann-Kendall (Kendall tau vs year) on annual PEP creations, 2001-2025",
            "tau": round(float(tau), 4), "p": float(p), "theil_sen_slope_per_year": round(float(slope), 3),
            "theil_sen_ci95": [round(float(lo), 3), round(float(hi), 3)],
            "glm": "NegativeBinomial" if model is not pois else "Poisson", "poisson_dispersion": round(disp, 3),
            "rate_ratio_per_decade": round(math.exp(b), 3),
            "rr_ci95": [round(math.exp(b - 1.96 * se), 3), round(math.exp(b + 1.96 * se), 3)],
            "series": {int(k): int(v) for k, v in y.items()},
            "supported": bool(p < ALPHA)}


def accepted_flag(d: pd.DataFrame) -> pd.Series:
    return d["status"].isin(["Final", "Accepted", "Provisional"]) | (
        d["status"].eq("Superseded") & d["status_path"].str.contains("Accepted|Final", na=False))


def h2(df: pd.DataFrame) -> dict:
    st = df[df["type"].eq("Standards Track")]
    open_share = st.groupby("year")["open"].mean()
    keep_years = open_share[open_share <= 0.25].index
    dec = st[~st["open"] & st["year"].isin(keep_years)].copy()
    dec["acc"] = accepted_flag(dec).astype(int)
    X = sm.add_constant((dec["year"] - 2000) / 10.0)
    fit = sm.Logit(dec["acc"], X).fit(disp=0)
    b, se = float(fit.params.iloc[1]), float(fit.bse.iloc[1])
    # sensitivity: all decided, every cohort
    alld = st[~st["open"]].copy()
    alld["acc"] = accepted_flag(alld).astype(int)
    f2 = sm.Logit(alld["acc"], sm.add_constant((alld["year"] - 2000) / 10.0)).fit(disp=0)
    return {"test": "logistic regression accepted ~ creation year (per decade), decided ST PEPs, cohorts <=25% open",
            "n": int(len(dec)), "excluded_years": sorted(int(y) for y in set(st["year"]) - set(keep_years)),
            "odds_ratio_per_decade": round(math.exp(b), 3),
            "or_ci95": [round(math.exp(b - 1.96 * se), 3), round(math.exp(b + 1.96 * se), 3)],
            "p": float(fit.pvalues.iloc[1]),
            "sensitivity_all_cohorts": {"n": int(len(alld)), "odds_ratio_per_decade": round(math.exp(float(f2.params.iloc[1])), 3),
                                        "p": float(f2.pvalues.iloc[1])},
            "supported": bool(not (math.exp(b - 1.96 * se) <= 1 <= math.exp(b + 1.96 * se)))}


def decision_frame(df: pd.DataFrame, snap: pd.Timestamp, drop_sweeps: bool) -> pd.DataFrame:
    st = df[df["type"].eq("Standards Track") & ~df["decided_before_history"]].copy()
    if drop_sweeps:
        sw, ds = sweep_shas(), decision_shas()
        st = st[~st["number"].map(lambda n: ds.get(int(n)) in sw)]
    st["event"] = st["decided"].notna()
    st["t"] = np.where(st["event"], (st["decided"] - st["created"]).dt.days, (snap - st["created"]).dt.days) / YEAR
    st["era"] = pd.cut(st["year"], bins=[1999, 2006, 2012, 2018, 2026], labels=[f"{a}-{b}" for a, b in ERAS])
    return st


def h3(df: pd.DataFrame, snap: pd.Timestamp) -> dict:
    out = {}
    for name, drop in (("primary", False), ("without_sweep_decisions", True)):
        st = decision_frame(df, snap, drop)
        chi2, p = survdiff(st["t"].clip(lower=1e-6).to_numpy(), st["event"].astype(int).to_numpy(), st["era"].astype(str).to_numpy())
        out[name] = {"n": int(len(st)), "chi2": round(float(chi2), 3), "df": 3, "p": float(p)}
    return {"test": "log-rank, time from creation to decision across 4 creation eras (open PEPs censored)",
            **out, "p": out["primary"]["p"], "supported": bool(out["primary"]["p"] < ALPHA)}


def h4(df: pd.DataFrame, snap: pd.Timestamp) -> dict:
    st = df[df["type"].eq("Standards Track") & df["decided"].notna()].copy()
    st["acc"] = accepted_flag(st)
    before = st[st["decided"] < TRANSFER_OF_POWER]
    after = st[st["decided"] > FIRST_SC_VOTE_CLOSED]
    table = [[int(before["acc"].sum()), int((~before["acc"]).sum())], [int(after["acc"].sum()), int((~after["acc"]).sum())]]
    odds, p_fisher = stats.fisher_exact(table)
    frame = decision_frame(df, snap, False)
    grp = np.where(frame["created"] < TRANSFER_OF_POWER, "BDFL", np.where(frame["created"] > FIRST_SC_VOTE_CLOSED, "SC", "gap"))
    keep = grp != "gap"
    chi2, p_lr = survdiff(frame.loc[keep, "t"].clip(lower=1e-6).to_numpy(), frame.loc[keep, "event"].astype(int).to_numpy(), grp[keep])
    return {"test": "Fisher exact on acceptance by decision era; log-rank on decision time by creation era",
            "acceptance": {"bdfl_accepted": table[0][0], "bdfl_decided": sum(table[0]),
                           "sc_accepted": table[1][0], "sc_decided": sum(table[1]),
                           "bdfl_rate": round(table[0][0] / sum(table[0]), 4), "sc_rate": round(table[1][0] / sum(table[1]), 4),
                           "odds_ratio": round(float(odds), 3), "p": float(p_fisher)},
            "decision_time": {"chi2": round(float(chi2), 3), "p": float(p_lr),
                              "n_bdfl": int((grp == "BDFL").sum()), "n_sc": int((grp == "SC").sum())},
            "p_acceptance": float(p_fisher), "p_time": float(p_lr),
            "note": "association only: governance era is confounded with calendar time",
            "supported": bool(p_fisher < ALPHA or p_lr < ALPHA)}


def h5(df: pd.DataFrame) -> dict:
    rel = json.loads((DERIVED / "layers.json").read_text(encoding="utf-8"))["releases"]
    snap = pd.Timestamp(json.loads((DERIVED / "validation.json").read_text(encoding="utf-8"))["snapshot_date"])
    # completed cycles only: a cycle whose closing freeze is still in the future has not
    # had its pre-freeze stretch yet, so including it would bias positions early
    freezes = sorted(pd.Timestamp(r["feature_freeze"]) for r in rel
                     if r["feature_freeze"] and r["version"].startswith("3.") and int(r["version"].split(".")[1]) >= 8
                     and pd.Timestamp(r["feature_freeze"]) <= snap)
    lo_bound, hi_bound = freezes[0], freezes[-1]  # 3.8 beta 1 .. 3.15 beta 1

    def positions(frame: pd.DataFrame) -> np.ndarray:
        u = []
        for d in frame["accepted"].dropna():
            if not (lo_bound <= d < hi_bound):
                continue
            nxt = next(f for f in freezes if f > d)
            prv = max(f for f in freezes if f <= d)
            u.append((d - prv).days / (nxt - prv).days)
        return np.array(u)

    st = df[df["type"].eq("Standards Track")]
    u = positions(st[st["python_version"].str.match(r"^3\.\d+", na=False)])
    ks = stats.kstest(u, "uniform")
    u_all = positions(st)
    ks_all = stats.kstest(u_all, "uniform")
    last_q = int((u >= 0.75).sum())
    return {"test": "position of ST acceptances within the feature-freeze cycle (3.8 b1 .. 3.15 b1) vs Uniform(0,1), KS",
            "n": int(len(u)), "ks_stat": round(float(ks.statistic), 4), "p": float(ks.pvalue),
            "share_in_last_quarter_of_cycle": round(last_q / len(u), 4) if len(u) else None,
            "binomial_last_quarter_vs_0.25": float(stats.binomtest(last_q, len(u), 0.25).pvalue) if len(u) else None,
            "histogram_deciles": np.histogram(u, bins=10, range=(0, 1))[0].tolist(),
            "sensitivity_all_st_acceptances": {"n": int(len(u_all)), "ks_stat": round(float(ks_all.statistic), 4),
                                               "p": float(ks_all.pvalue)},
            "supported": bool(ks.pvalue < ALPHA)}


def h6() -> dict:
    n = json.loads((DERIVED / "nlp.json").read_text(encoding="utf-8"))
    m = n["holdout_metrics"]
    return {"test": "held-out F1 of the development-set lexicon classifier vs diff ground truth",
            "f1": m["f1"], "f1_ci95": m["f1_ci95"], "precision": m["precision"], "recall": m["recall"],
            "bar": n["f1_bar"], "semantics": n["semantics"], "p": None, "supported": bool(m["f1"] >= n["f1_bar"])}


def h7(df: pd.DataFrame) -> dict:
    ch = pd.read_csv(DERIVED / "chains_per_pep.csv")
    st = df[df["type"].eq("Standards Track") & df["decided"].notna() & ~df["decided_before_history"]].merge(
        ch[["pep", "commits_before_decision"]], left_on="number", right_on="pep", how="left")
    st = st[st["commits_before_decision"].notna()].copy()
    st["acc"] = accepted_flag(st).astype(int)
    st["x"] = np.log1p(st["commits_before_decision"])
    era = pd.get_dummies(pd.cut(st["year"], bins=[1999, 2006, 2012, 2018, 2026]), drop_first=True, dtype=float)
    X = sm.add_constant(pd.concat([st[["x"]], era], axis=1))
    fit = sm.Logit(st["acc"], X).fit(disp=0)
    b, se = float(fit.params["x"]), float(fit.bse["x"])
    return {"test": "logistic regression accepted ~ log1p(commits before decision) + era dummies",
            "n": int(len(st)), "odds_ratio_per_log_unit": round(math.exp(b), 3),
            "or_ci95": [round(math.exp(b - 1.96 * se), 3), round(math.exp(b + 1.96 * se), 3)], "p": float(fit.pvalues["x"]),
            "median_commits_before_decision": {"accepted": float(st.loc[st["acc"] == 1, "commits_before_decision"].median()),
                                               "not_accepted": float(st.loc[st["acc"] == 0, "commits_before_decision"].median())},
            "note": "reverse causation is possible: accepted PEPs get edited toward acceptance",
            "supported": bool(not (math.exp(b - 1.96 * se) <= 1 <= math.exp(b + 1.96 * se)))}


def shipped_path(repo: str, sha: str, path: str, cache: dict) -> bool:
    """Inside the importable package: under src/, or a top-level dir holding __init__.py."""
    if (repo, sha) not in cache:
        gdir = REPOS / (repo.replace("/", "__", 1) + ".git")
        listing = subprocess.run(["git", "--git-dir", str(gdir), "ls-tree", "-r", "--name-only", sha],
                                 capture_output=True, encoding="utf-8", errors="replace").stdout.splitlines()
        cache[(repo, sha)] = {p.split("/")[0] for p in listing if p.count("/") == 1 and p.endswith("/__init__.py")}
    top = path.split("/")[0]
    if top == "src":
        return True
    return top in cache[(repo, sha)] and top not in NON_SHIPPED_TOP


def h8_h9() -> tuple[dict, dict]:
    a = json.loads((DERIVED / "adoption.json").read_text(encoding="utf-8"))
    h8 = {"test": "Spearman(release date, KM median years from release to first use), idioms released 2013+",
          "rho": a["H8"]["spearman_rho"], "p": a["H8"]["p"], "n_idioms": a["H8"]["n_idioms"],
          "sensitivity_rmst_2_5y": a["H8"]["sensitivity_rmst_2_5y"],
          # the hypothesis is directional (adoption got FASTER): later release -> shorter time -> rho < 0
          "supported": bool(a["H8"]["p"] < ALPHA and a["H8"]["spearman_rho"] < 0)}
    s = a["H9"]["syntax"]
    bt = stats.binomtest(s["after_gate"], s["n"], 0.5)
    h9 = {"test": "share of syntax-idiom first uses at/after the requires-python gate; Wilson CI; binomial vs 0.5",
          **{k: s[k] for k in ("after_gate", "n", "share", "ci95", "excluded_undeclared_floor")},
          "p": float(bt.pvalue), "annotation_only": a["H9"]["annotation_only"],
          "supported": bool(s["ci95"][0] is not None and s["ci95"][0] > 0.5)}

    # explanatory, not pre-registered: where do early vs on-time first uses live?
    files = {(f["repo"], f["idiom"]): f for f in json.loads((DERIVED / "firstuse_files.json").read_text(encoding="utf-8"))}
    snaps = {}
    for line in open(DERIVED / "adoption_snapshots.jsonl", encoding="utf-8"):
        r = json.loads(line)
        snaps[(r["repo"], r["commit_date"][:10] if r["snapshot"] == "HEAD" else r["snapshot"])] = r["sha"]
    syntax = {"fstring", "funcann", "varann", "async_def", "walrus", "posonly", "match", "except_star", "typeparams"}
    cache, rows = {}, []
    for fu in a["first_use"]:
        if fu["idiom"] not in syntax or not fu["first_use"] or fu["left_censored"] or not fu["floor_at_first_use"]:
            continue
        f = files.get((fu["repo"], fu["idiom"]))
        if not f or not f["paths"]:
            continue
        sha = snaps[(fu["repo"], fu["first_use"])]
        any_shipped = any(shipped_path(fu["repo"], sha, p, cache) for p in f["paths"])
        vt = lambda v: tuple(int(x) for x in v.split("."))  # noqa: E731
        rows.append({"early": vt(fu["floor_at_first_use"]) < vt(fu["gate"]), "shipped": any_shipped,
                     "repo": fu["repo"], "idiom": fu["idiom"], "paths": f["paths"][:3]})
    t = pd.DataFrame(rows)
    ct = [[int(((t["early"]) & ~t["shipped"]).sum()), int(((t["early"]) & t["shipped"]).sum())],
          [int((~t["early"] & ~t["shipped"]).sum()), int((~t["early"] & t["shipped"]).sum())]]
    odds, p = stats.fisher_exact(ct)
    h9["explanatory_location"] = {
        "pre_registered": False,
        "rule": "shipped = path under src/ or under a top-level directory containing __init__.py (not docs/tests/scripts/...)",
        "early_nonshipped": ct[0][0], "early_shipped": ct[0][1],
        "ontime_nonshipped": ct[1][0], "ontime_shipped": ct[1][1],
        "fisher_odds_ratio": round(float(odds), 3) if np.isfinite(odds) else None, "fisher_p": float(p),
        "early_examples": t[t["early"]][["repo", "idiom", "paths", "shipped"]].to_dict("records")}
    return h8, h9


def main() -> int:
    df, snap = load()
    res = {"H1": h1(df), "H2": h2(df), "H3": h3(df, snap), "H4": h4(df, snap), "H5": h5(df),
           "H6": h6(), "H7": h7(df)}
    res["H8"], res["H9"] = h8_h9()
    fam = {"H1": res["H1"]["p"], "H2": res["H2"]["p"], "H3": res["H3"]["p"],
           "H4a": res["H4"]["p_acceptance"], "H4b": res["H4"]["p_time"], "H5": res["H5"]["p"],
           "H7": res["H7"]["p"], "H8": res["H8"]["p"], "H9": res["H9"]["p"]}
    adj = holm(fam)
    res["holm"] = {k: {"p_raw": v, "p_holm": adj[k], "significant_after_holm": bool(adj[k] < ALPHA)} for k, v in fam.items()}

    # Verdicts under the plan's criteria. The plan applies Holm to the whole
    # family, so every p-based criterion is judged on the ADJUSTED p (the
    # conservative reading); CI-based criteria (H2, H7, H9) and the F1 bar (H6)
    # are unaffected. Where the literal raw-p reading would differ, both are kept.
    def ci_excludes_one(ci): return not (ci[0] <= 1 <= ci[1])
    verdict = {
        "H1": adj["H1"] < ALPHA,
        "H2": ci_excludes_one(res["H2"]["or_ci95"]),
        "H3": adj["H3"] < ALPHA,
        "H4": adj["H4a"] < ALPHA or adj["H4b"] < ALPHA,
        "H5": adj["H5"] < ALPHA,
        "H6": res["H6"]["supported"],
        "H7": ci_excludes_one(res["H7"]["or_ci95"]),
        "H8": adj["H8"] < ALPHA and res["H8"]["rho"] < 0,
        "H9": res["H9"]["ci95"][0] > 0.5,
    }
    raw_reading = {"H1": fam["H1"] < ALPHA, "H3": fam["H3"] < ALPHA,
                   "H4": fam["H4a"] < ALPHA or fam["H4b"] < ALPHA, "H5": fam["H5"] < ALPHA,
                   "H8": fam["H8"] < ALPHA and res["H8"]["rho"] < 0}
    for k, v in verdict.items():
        res[k]["supported"] = bool(v)
        if k in raw_reading and raw_reading[k] != v:
            res[k]["verdict_differs_under_raw_p"] = bool(raw_reading[k])
    (DERIVED / "hypotheses.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    for k in ("H1", "H2", "H3", "H4", "H5", "H6", "H7", "H8", "H9"):
        r = res[k]
        brief = {x: r[x] for x in r if x not in ("test", "series", "histogram_deciles", "early_examples")
                 and not isinstance(r[x], (list,)) or x in ("or_ci95", "rr_ci95", "ci95", "theil_sen_ci95", "f1_ci95")}
        print(k, "SUPPORTED" if r["supported"] else "not supported", json.dumps(brief, default=str)[:600])
    print("holm:", json.dumps(res["holm"], indent=None))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
