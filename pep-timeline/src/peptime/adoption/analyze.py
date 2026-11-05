"""Idiom adoption over time in the corpus -> data/derived/adoption.json.

    uv run python -m peptime.adoption.analyze

Inputs: the quarterly snapshot counts (scan.py), the canonical PEP index and
the official release dates. Every idiom's release date is looked up from its
PEP's `Python-Version`, never typed in.

Definitions
-----------
share        modern / (modern + legacy) for a paired idiom, computed only when
             the repository has >= MIN_OCC occurrences at that snapshot
first use    first snapshot (quarter resolution) whose modern count > 0
floor        lowest Python minor version admitted by the repository's
             declared requires-python at that snapshot (unknown if undeclared)
gate         the version whose syntax the idiom needs. For function
             annotations that is 3.0 (PEP 3107 syntax; PEP 484 gave it
             type-hint meaning in 3.5). Annotation-only idioms (PEP 585, 604)
             can appear earlier behind `from __future__ import annotations`
             (PEP 563; PEP 585 states this for 3.7+), so they are analysed
             separately, as pre-registered.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.version import Version
from scipy import stats
from statsmodels.duration.survfunc import SurvfuncRight

from peptime.adoption.detectors import IDIOMS
from peptime.releases import release_lookup

ROOT = Path(__file__).resolve().parents[3]
DERIVED = ROOT / "data" / "derived"

MIN_OCC = 5
YEAR = 365.25
CANDIDATES = ["2.6", "2.7"] + [f"3.{i}" for i in range(0, 17)]
GATE_OVERRIDE = {"funcann": "3.0"}
SYNTAX = {"fstring", "funcann", "varann", "async_def", "walrus", "posonly", "match", "except_star", "typeparams"}
ANNOTATION_ONLY = {"generics", "union"}


def floor_of(spec: str | None) -> str | None:
    if not spec:
        return None
    try:
        s = SpecifierSet(spec.replace(" ", ""))
    except InvalidSpecifier:
        return None
    for v in CANDIDATES:
        if s.contains(Version(v + ".99"), prereleases=True) or s.contains(Version(v), prereleases=True):
            return v
    return None


def vt(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in v.split("."))


def km_median(t: np.ndarray, e: np.ndarray) -> tuple[float | None, list[dict]]:
    if len(t) == 0:
        return None, []
    sf = SurvfuncRight(np.clip(t, 1e-6, None), e.astype(int))
    below = np.where(sf.surv_prob <= 0.5)[0]
    curve = [{"t": 0.0, "s": 1.0}] + [{"t": round(float(a), 3), "s": round(float(b), 4)}
                                      for a, b in zip(sf.surv_times, sf.surv_prob)]
    return (round(float(sf.surv_times[below[0]]), 3) if len(below) else None), curve


def rmst(t: np.ndarray, e: np.ndarray, tau: float) -> float:
    """Restricted mean time to first use up to tau (area under the KM curve)."""
    sf = SurvfuncRight(np.clip(t, 1e-6, None), e.astype(int))
    times = np.concatenate([[0.0], sf.surv_times[sf.surv_times < tau], [tau]])
    surv = np.concatenate([[1.0], sf.surv_prob[sf.surv_times < tau]])
    return round(float(np.sum(np.diff(times) * surv)), 3)


def main() -> int:
    snaps = pd.DataFrame([json.loads(line) for line in open(DERIVED / "adoption_snapshots.jsonl", encoding="utf-8")])
    snaps["date"] = pd.to_datetime(np.where(snaps["snapshot"] == "HEAD", snaps["commit_date"].str[:10], snaps["snapshot"]))
    snaps["floor"] = snaps["requires_python"].map(lambda r: floor_of(r["spec"]) if isinstance(r, dict) else None)
    snaps = snaps.sort_values(["repo", "date"]).reset_index(drop=True)
    head_date = snaps.groupby("repo")["date"].max()
    first_date = snaps.groupby("repo")["date"].min()

    index = pd.read_json(DERIVED / "pep_index.json", dtype=False).set_index("number")
    rel = release_lookup()
    meta = {}
    for i in IDIOMS:
        ver = index.loc[i.pep, "python_version"]
        meta[i.key] = {"key": i.key, "pep": i.pep, "label": i.label, "modern": i.modern, "legacy": i.legacy,
                       "paired": i.paired, "version": ver, "release": rel[ver]["date"],
                       "gate": GATE_OVERRIDE.get(i.key, ver),
                       "kind": "syntax" if i.key in SYNTAX else ("annotation-only" if i.key in ANNOTATION_ONLY else "runtime API")}
        if i.key == "funcann":
            meta[i.key]["curve"] = "coverage: annotated functions / all functions"

    # ---------------- per-repo series --------------------------------------
    series = {}
    for key, m in meta.items():
        per_repo = {}
        for repo, g in snaps.groupby("repo"):
            pts = []
            for r in g.itertuples():
                c = r.counts
                if key == "funcann":
                    # annotations vs `# type:` comments is ~100% wherever either exists,
                    # so the informative quantity is COVERAGE: annotated / all functions
                    mod, leg = c["funcann_modern"], c["funcann_legacy"]
                    share = mod / c["funcs"] if c["funcs"] >= MIN_OCC else None
                    pts.append({"d": r.date.date().isoformat(), "m": mod, "l": leg, "funcs": c["funcs"],
                                "s": round(share, 4) if share is not None else None})
                    continue
                if m["paired"]:
                    mod, leg = c[f"{key}_modern"], c[f"{key}_legacy"]
                    share = mod / (mod + leg) if mod + leg >= MIN_OCC else None
                    pts.append({"d": r.date.date().isoformat(), "m": mod, "l": leg,
                                "s": round(share, 4) if share is not None else None})
                else:
                    n = c[key]
                    pts.append({"d": r.date.date().isoformat(), "n": n,
                                "per_kloc": round(1000 * n / c["loc"], 4) if c["loc"] else None})
            per_repo[repo] = pts
        series[key] = per_repo

    # ---------------- median curves (equal weight per repo) ----------------
    curves = {}
    quarters = sorted(snaps.loc[snaps["snapshot"] != "HEAD", "date"].unique())
    for key, m in meta.items():
        rows = []
        for q in quarters:
            qd = pd.Timestamp(q).date().isoformat()
            vals = []
            for pts in series[key].values():
                p = next((p for p in pts if p["d"] == qd), None)
                if p is None:
                    continue
                v = p["s"] if m["paired"] else (1.0 if p["n"] > 0 else 0.0)
                if v is not None:
                    vals.append(v)
            if len(vals) >= 3:
                rows.append({"d": qd, "n_repos": len(vals), "median": round(float(np.median(vals)), 4),
                             "p25": round(float(np.percentile(vals, 25)), 4),
                             "p75": round(float(np.percentile(vals, 75)), 4), "mean": round(float(np.mean(vals)), 4)})
        curves[key] = rows

    # ---------------- first use, gates --------------------------------------
    first_use = []
    for key, m in meta.items():
        release = pd.Timestamp(m["release"])
        for repo, g in snaps.groupby("repo"):
            col = f"{key}_modern" if m["paired"] else key
            used = g[g["counts"].map(lambda c: c[col] > 0)]
            fu = used["date"].min() if len(used) else None
            left_censored = fu is not None and fu == first_date[repo]
            gate_open = g[g["floor"].map(lambda f: isinstance(f, str) and vt(f) >= vt(m["gate"]))]["date"].min()
            at_fu = g[g["date"] == fu].iloc[0] if fu is not None else None
            future_import = bool(at_fu is not None and at_fu["counts"]["future_annotations"] > 0)
            first_use.append({
                "idiom": key, "repo": repo, "release": m["release"],
                "observed_at_release": bool(first_date[repo] <= release),
                "first_use": fu.date().isoformat() if fu is not None else None,
                "left_censored": bool(left_censored),
                "years_release_to_first_use": round((fu - release).days / YEAR, 3) if fu is not None else None,
                "followup_years": round((head_date[repo] - release).days / YEAR, 3),
                "floor_at_first_use": at_fu["floor"] if at_fu is not None and isinstance(at_fu["floor"], str) else None,
                "gate": m["gate"],
                "gate_open": gate_open.date().isoformat() if pd.notna(gate_open) else None,
                "future_import_at_first_use": future_import,
            })
    fu_df = pd.DataFrame(first_use)

    # ---------------- H8: time from release to first use ------------------
    h8_rows = []
    for key, m in meta.items():
        if pd.Timestamp(m["release"]) < pd.Timestamp("2013-01-01"):
            continue  # released before the observation window
        sub = fu_df[(fu_df["idiom"] == key) & fu_df["observed_at_release"]]
        t = np.where(sub["first_use"].notna(), sub["years_release_to_first_use"], sub["followup_years"]).astype(float)
        e = sub["first_use"].notna().to_numpy()
        t = np.clip(t, 0, None)
        med, curve = km_median(t, e)
        h8_rows.append({"idiom": key, "release": m["release"], "n_repos": int(len(sub)), "users": int(e.sum()),
                        "km_median_years": med, "rmst_2_5y": rmst(t, e, 2.5) if len(sub) else None, "km": curve})
    h8 = pd.DataFrame(h8_rows)
    # pre-registered: Spearman(release date, KM median); "not reached" ranks as longest (ties)
    ranks = h8["km_median_years"].fillna(np.inf)
    rho, p = stats.spearmanr(pd.to_datetime(h8["release"]).map(pd.Timestamp.toordinal), ranks)
    # not pre-registered sensitivity: RMST at 2.5 years (defined for every idiom)
    ok = h8["rmst_2_5y"].notna() & (pd.to_datetime(h8["release"]) <= pd.Timestamp("2024-03-18"))
    rho2, p2 = stats.spearmanr(pd.to_datetime(h8.loc[ok, "release"]).map(pd.Timestamp.toordinal), h8.loc[ok, "rmst_2_5y"])

    # ---------------- H9: first use vs requires-python floor --------------
    def gate_rows(keys: set[str]) -> pd.DataFrame:
        s = fu_df[fu_df["idiom"].isin(keys) & fu_df["first_use"].notna() & ~fu_df["left_censored"]]
        return s[s["floor_at_first_use"].notna()]

    syn = gate_rows(SYNTAX)
    after = syn.apply(lambda r: vt(r["floor_at_first_use"]) >= vt(r["gate"]), axis=1)
    k, n = int(after.sum()), int(len(syn))
    from peptime.layers import wilson  # local import keeps module import order simple
    lo, hi = wilson(k, n)
    ann = gate_rows(ANNOTATION_ONLY)
    ann_after = ann.apply(lambda r: vt(r["floor_at_first_use"]) >= vt(r["gate"]), axis=1)
    ann_future = ann[~ann_after]["future_import_at_first_use"]

    out = {
        "min_occurrences_for_share": MIN_OCC,
        "idioms": list(meta.values()),
        "repos": sorted(snaps["repo"].unique()),
        "repo_windows": {r: {"first": first_date[r].date().isoformat(), "head": head_date[r].date().isoformat()}
                         for r in first_date.index},
        "floors": {repo: [{"d": r.date.date().isoformat(), "floor": r.floor if isinstance(r.floor, str) else None,
                           "src": (r.requires_python or {}).get("source") if isinstance(r.requires_python, dict) else None}
                          for r in g.itertuples()] for repo, g in snaps.groupby("repo")},
        "series": series,
        "curves": curves,
        "first_use": first_use,
        "H8": {"rows": h8_rows, "spearman_rho": round(float(rho), 4), "p": float(p), "n_idioms": int(len(h8)),
               "sensitivity_rmst_2_5y": {"rho": round(float(rho2), 4), "p": float(p2), "n": int(ok.sum()),
                                         "pre_registered": False}},
        "H9": {"syntax": {"after_gate": k, "n": n, "share": round(k / n, 4) if n else None, "ci95": [lo, hi],
                          "excluded_undeclared_floor": int(len(fu_df[fu_df["idiom"].isin(SYNTAX) & fu_df["first_use"].notna()
                                                                     & ~fu_df["left_censored"] & fu_df["floor_at_first_use"].isna()])),
                          "before_gate_examples": syn[~after][["idiom", "repo", "first_use", "floor_at_first_use", "gate"]].to_dict("records")},
               "annotation_only": {"after_gate": int(ann_after.sum()), "n": int(len(ann)),
                                   "before_gate": int((~ann_after).sum()),
                                   "before_gate_with_future_import": int(ann_future.sum())}},
    }
    (DERIVED / "adoption.json").write_text(json.dumps(out, default=str), encoding="utf-8")
    print("H8:", {k2: out["H8"][k2] for k2 in ("spearman_rho", "p", "n_idioms", "sensitivity_rmst_2_5y")})
    print(h8[["idiom", "release", "n_repos", "users", "km_median_years", "rmst_2_5y"]].to_string())
    print("H9 syntax:", {k2: v for k2, v in out["H9"]["syntax"].items() if k2 != "before_gate_examples"})
    print("  before-gate examples:", out["H9"]["syntax"]["before_gate_examples"][:10])
    print("H9 annotation-only:", out["H9"]["annotation_only"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
