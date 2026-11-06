"""The tier 3 experiments of docs/09: the pre-registered test, then the exploratory ones.

Each function takes the table from dataset.build and returns plain results
(dicts and frames) for the notebook. Nothing here is tuned on test data: the
model settings are fixed in score.SETTINGS, and every split holds out whole
repositories.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

from .features import BASELINE, FAMILIES, training_weights
from .score import (brier, brier_base, calibrated_oof, group_folds, leave_agent_out_splits, matched_pair_auc, model,
                    precision_at_share, pu_correct, raw_oof, repo_bootstrap, weighted_auc, weighted_pr_auc)

FEATURES = [c for fam in FAMILIES.values() for c in fam]
# The analysis window (docs/09, amended 2026-11-05): commits from 2020 on. Mining keeps all history,
# since each author's earlier commits feed the author-relative inputs, but nothing earlier is analysed.
ANALYSIS_FROM = pd.Timestamp("2020-01-01")
AI_ERA = pd.Timestamp("2025-01-01")


def in_window(df: pd.DataFrame) -> pd.DataFrame:
    """Commits inside the analysis window."""
    return df[df["when"] >= ANALYSIS_FROM]
CUTOFFS = [pd.Timestamp(x) for x in ("2025-07-01", "2025-10-01", "2026-01-01", "2026-04-01")]
PASS = {"heldout_repo_auc": 0.75, "leave_agent_out_auc": 0.70, "later_quarter_auc": 0.70}
NEG_PER_REPO = 300


# ---- the two designs ------------------------------------------------------------------
def design_a(df: pd.DataFrame, human_era_end: pd.Timestamp, seed: int = 0) -> pd.DataFrame:
    """Declared AI against human-era commits, at most NEG_PER_REPO negatives per repository."""
    pos = df[df["label"] == "declared_ai"]
    neg = df[(df["label"].isin(["human_era", "unknown"])) & (df["when"] < human_era_end)]
    # A seeded shuffle, then the first NEG_PER_REPO of each repository. (groupby().apply would drop the
    # grouping column under pandas 3, losing the repository of every negative.)
    neg = neg.sample(frac=1.0, random_state=seed)
    neg = neg[neg.groupby("full_name").cumcount() < NEG_PER_REPO]
    out = pd.concat([pos.assign(y=1), neg.assign(y=0)]).reset_index(drop=True)
    return out


def design_b(df: pd.DataFrame) -> pd.DataFrame:
    """Declared AI against unknown commits of the same period (2025 on): positive-unlabelled."""
    d = df[(df["when"] >= AI_ERA) & df["label"].isin(["declared_ai", "unknown"])]
    return d.assign(y=(d["label"] == "declared_ai").astype(int)).reset_index(drop=True)


# ---- the pre-registered test -------------------------------------------------------------
def heldout_repos(d: pd.DataFrame, design: str, features=FEATURES, seed: int = 0) -> dict:
    w = training_weights(d, "y", agent_col="agent")
    calib = w if design == "A" else np.ones(len(d))
    p = calibrated_oof(d[features], d["y"], w, d["full_name"], folds=5, seed=seed, calib_w=calib)
    y, g = d["y"].to_numpy(), d["full_name"].to_numpy()
    eval_w = w if design == "A" else calib
    res = {
        "n": len(d), "positives": int(y.sum()), "repositories": int(d["full_name"].nunique()),
        "auc": weighted_auc(y, p, w), "auc_ci": repo_bootstrap(y, p, w, g, weighted_auc, B=500, seed=seed),
        "pr_auc": weighted_pr_auc(y, p, w), "precision_at_share": precision_at_share(y, p),
        "brier": brier(y, p, eval_w), "brier_base": brier_base(y, eval_w),
    }
    res["calibration"] = calibration_table(y, p, eval_w)
    return res, p


def calibration_table(y, p, w, bins: int = 10) -> pd.DataFrame:
    edges = np.linspace(0, 1, bins + 1)
    k = np.clip(np.digitize(p, edges[1:-1]), 0, bins - 1)
    t = pd.DataFrame({"bin": k, "y": y, "p": p, "w": w})
    agg = t.groupby("bin").apply(lambda g: pd.Series({
        "mean_score": np.average(g.p, weights=g.w), "observed": np.average(g.y, weights=g.w), "n": len(g)}))
    return agg.reset_index()


def leave_agent_out(d: pd.DataFrame, features=FEATURES, seed: int = 0) -> pd.DataFrame:
    rows = []
    for agent, (train, test) in leave_agent_out_splits(d, "y", "agent"):
        tr, te = d.loc[train], d.loc[test]
        row = {"agent": agent, "test_positives": int(te["y"].sum()), "test_negatives": int((te["y"] == 0).sum()),
               "test_repositories": te["full_name"].nunique()}
        if te["y"].nunique() < 2 or tr["y"].nunique() < 2:
            # e.g. design A, when the agent's repositories are too young to hold human-era commits
            rows.append({**row, "auc": np.nan, "auc_ci": (np.nan, np.nan)})
            continue
        m = model(seed).fit(tr[features], tr["y"], sample_weight=training_weights(tr, "y", agent_col="agent"))
        p = m.predict_proba(te[features])[:, 1]
        w = training_weights(te, "y", agent_col="agent")
        rows.append({**row, "auc": weighted_auc(te["y"], p, w),
                     "auc_ci": repo_bootstrap(te["y"], p, w, te["full_name"], weighted_auc, B=300, seed=seed)})
    return pd.DataFrame(rows)


def later_quarters(d: pd.DataFrame, design: str, features=FEATURES, seed: int = 0) -> pd.DataFrame:
    fold = group_folds(d["full_name"], 5, seed)
    rows = []
    for cut in CUTOFFS:
        ys, ps, ws, gs = [], [], [], []
        for f in range(5):
            in_tr, in_te = fold != f, fold == f
            early, late = (d["when"] < cut).to_numpy(), (d["when"] >= cut).to_numpy()
            if design == "A":  # negatives are all before 2021: split them by repository only
                neg = (d["y"] == 0).to_numpy()
                tr = in_tr & ((neg) | early)
                te = in_te & ((neg) | late)
            else:
                tr, te = in_tr & early, in_te & late
            a, b = d[tr], d[te]
            if a["y"].nunique() < 2 or b["y"].nunique() < 2:
                continue
            m = model(seed).fit(a[features], a["y"], sample_weight=training_weights(a, "y", agent_col="agent"))
            ys.append(b["y"].to_numpy()); ps.append(m.predict_proba(b[features])[:, 1])
            ws.append(training_weights(b, "y", agent_col="agent")); gs.append(b["full_name"].to_numpy())
        if not ys:
            continue
        y, p, w, g = map(np.concatenate, (ys, ps, ws, gs))
        rows.append({"cutoff": cut.date(), "test_positives": int(y.sum()), "auc": weighted_auc(y, p, w),
                     "auc_ci": repo_bootstrap(y, p, w, g, weighted_auc, B=300, seed=seed)})
    return pd.DataFrame(rows)


def verdict(held: dict, lao: pd.DataFrame, late: pd.DataFrame) -> dict:
    need = lao[lao["agent"].isin(["Claude Code", "Copilot"])]
    counted = late[late["test_positives"] >= 200]
    checks = {
        "heldout_repo_auc": held["auc"] >= PASS["heldout_repo_auc"],
        "leave_agent_out_auc": len(need) == 2 and bool((need["auc"] >= PASS["leave_agent_out_auc"]).all()),
        "later_quarter_auc": len(counted) > 0 and bool((counted["auc"] >= PASS["later_quarter_auc"]).all()),
        "brier_beats_base_rate": held["brier"] < held["brier_base"],
    }
    return {**checks, "passes": all(checks.values())}


# ---- exploratory ---------------------------------------------------------------------------
def input_drift(df: pd.DataFrame) -> pd.DataFrame:
    """E2: yearly medians of the main inputs, per label."""
    keys = ["msg_words", "msg_lines", "lines_added", "files_changed", "gap_minutes"]
    d = df[df["label"] != "bot"]
    return d.groupby(["label", "year"])[keys].median().reset_index().merge(
        d.groupby(["label", "year"]).size().rename("n").reset_index(), on=["label", "year"])


def human_era_scores_by_year(df: pd.DataFrame, a: pd.DataFrame, human_era_end, features=FEATURES, seed=0):
    """E3: design A scores every human-era commit with a model that never saw its repository."""
    folds = pd.Series(group_folds(a["full_name"], 5, seed), index=a.index)
    repo_fold = a.assign(f=folds).groupby("full_name")["f"].first()
    he = df[(df["label"] == "human_era") & (df["when"] < human_era_end) & df["full_name"].isin(repo_fold.index)]
    he_fold = he["full_name"].map(repo_fold).to_numpy()
    scores = np.empty(len(he))
    for f in range(5):
        tr = a[folds != f]
        m = model(seed).fit(tr[features], tr["y"], sample_weight=training_weights(tr, "y", agent_col="agent"))
        idx = np.flatnonzero(he_fold == f)
        if len(idx):
            scores[idx] = m.predict_proba(he.iloc[idx][features])[:, 1]
    out = he[["full_name", "year"]].assign(score=scores)
    # each repository counts once per year, so busy repositories do not set the trend
    per_repo = out.groupby(["year", "full_name"])["score"].mean().reset_index()
    return per_repo.groupby("year")["score"].agg(["mean", "median", "count"]).reset_index()


def ablations(d: pd.DataFrame, seed: int = 0) -> pd.DataFrame:
    """E4: drop one input family at a time, and the three-input baseline."""
    w = training_weights(d, "y", agent_col="agent")
    y, g = d["y"].to_numpy(), d["full_name"].to_numpy()
    sets = {"all": FEATURES, "baseline (3 inputs)": BASELINE}
    sets.update({f"without {fam}": [c for c in FEATURES if c not in cols] for fam, cols in FAMILIES.items()})
    rows = []
    for name, cols in sets.items():
        p = raw_oof(d[cols], y, w, g, seed=seed)
        rows.append({"inputs": name, "n_inputs": len(cols), "auc": weighted_auc(y, p, w),
                     "auc_ci": repo_bootstrap(y, p, w, g, weighted_auc, B=300, seed=seed)})
    return pd.DataFrame(rows)


def weighting(d: pd.DataFrame, seed: int = 0) -> pd.DataFrame:
    """E5: the same model trained under four weightings, all judged with the balanced weights."""
    judge = training_weights(d, "y", agent_col="agent")
    y, g = d["y"].to_numpy(), d["full_name"].to_numpy()
    rows = []
    for scheme in ("none", "class", "repo", "repo_agent"):
        w = training_weights(d, "y", agent_col="agent", scheme=scheme)
        p = raw_oof(d[FEATURES], y, w, g, seed=seed)
        rows.append({"training weights": scheme, "auc (balanced)": weighted_auc(y, p, judge),
                     "auc (every commit once)": weighted_auc(y, p, None)})
    return pd.DataFrame(rows)


class _Text:
    """TF-IDF of the masked message with logistic regression, fitted on training rows only."""

    def __init__(self, seed=0):
        self.vec = TfidfVectorizer(ngram_range=(1, 2), min_df=5, max_features=100_000, sublinear_tf=True)
        self.clf = LogisticRegression(C=1.0, max_iter=2000, random_state=seed)

    def fit(self, X, y, w):
        self.clf.fit(self.vec.fit_transform(X["masked"]), y, sample_weight=w)
        return self

    def predict_proba(self, X):
        return self.clf.predict_proba(self.vec.transform(X["masked"]))


def text_challenger(d: pd.DataFrame, seed: int = 0) -> dict:
    """E6: the text challenger on held-out repositories and on held-out agents."""
    w = training_weights(d, "y", agent_col="agent")
    y, g = d["y"].to_numpy(), d["full_name"].to_numpy()
    p = raw_oof(d[["masked"]], y, w, g, seed=seed, fit=lambda a, b, c: _Text(seed).fit(a, b, c))
    res = {"heldout_repo_auc": weighted_auc(y, p, w),
           "heldout_repo_auc_ci": repo_bootstrap(y, p, w, g, weighted_auc, B=300, seed=seed)}
    lao = []
    for agent, (train, test) in leave_agent_out_splits(d, "y", "agent"):
        tr, te = d.loc[train], d.loc[test]
        if te["y"].nunique() < 2 or tr["y"].nunique() < 2:
            lao.append({"agent": agent, "auc": np.nan})
            continue
        m = _Text(seed).fit(tr[["masked"]], tr["y"], training_weights(tr, "y", agent_col="agent"))
        pt = m.predict_proba(te[["masked"]])[:, 1]
        lao.append({"agent": agent, "auc": weighted_auc(te["y"], pt, training_weights(te, "y", agent_col="agent"))})
    res["leave_agent_out"] = pd.DataFrame(lao)
    return res


SIZE_BINS = {"lines_added": [-1, 0, 10, 50, 200, np.inf], "files_changed": [-1, 1, 5, 20, np.inf]}


def size_matched(d: pd.DataFrame, p: np.ndarray, design: str) -> dict:
    """E7: AUC over positive and negative pairs from the same repository, size bins and, for B, quarter."""
    k = d["full_name"].astype(str)
    for col, edges in SIZE_BINS.items():
        k = k + "|" + pd.cut(d[col], edges, labels=False).astype(str)
    if design == "B":
        k = k + "|" + d["quarter"].astype(str)
    auc, pairs = matched_pair_auc(d["y"], p, k)
    return {"auc": auc, "pairs": pairs}


def pu_scores(d_b: pd.DataFrame, p_b: np.ndarray) -> tuple[np.ndarray, float]:
    """Design B's calibrated out-of-fold chance of being marked, turned into a chance of AI."""
    return pu_correct(p_b, d_b["y"].to_numpy(), np.ones(len(d_b)))


# ---- the fill: both designs' scores for every unknown commit (point estimates) ----------------------
def fill_scores(df: pd.DataFrame, human_era_end, seed: int = 0) -> tuple[pd.DataFrame, float]:
    """Scores every unknown commit with both designs, for the distribution with unknown filled in.

    p_a is design A's score, calibrated at even odds: 0.5 means equally AI-like and human-like.
    p_b is design B's chance of AI, the chance of carrying a mark divided by c, the share of
    AI commits that carry one. Only p_b sums to an expected number of AI commits. B learned
    from 2025 on, so earlier commits are flagged out of its scope. No intervals here.
    """
    from sklearn.isotonic import IsotonicRegression
    unk = df[df["label"] == "unknown"]
    out = unk[["full_name", "commit_sha", "when"]].copy()
    oof = {}
    for design in ("A", "B"):
        d = design_a(df, human_era_end, seed) if design == "A" else design_b(df)
        w = training_weights(d, "y", agent_col="agent")
        y, g = d["y"].to_numpy(), d["full_name"].to_numpy()
        raw = raw_oof(d[FEATURES], y, w, g, seed=seed)
        calib = w if design == "A" else np.ones(len(d))
        iso = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip").fit(raw, y, sample_weight=calib)
        m = model(seed).fit(d[FEATURES], y, sample_weight=w)
        p = iso.predict(m.predict_proba(unk[FEATURES])[:, 1])
        if design == "B":
            c = float(np.mean(iso.predict(raw[y == 1])))
            p = np.clip(p / c, 0.0, 1.0)
        out["p_" + design.lower()] = p
        # out-of-fold scores of the training commits, through the same map: for catch and false-alarm rates
        oof[design] = d[["full_name", "commit_sha", "when", "label"]].assign(y=y, score=iso.predict(raw))
    out["in_scope_b"] = (out["when"] >= AI_ERA).to_numpy()
    fill_scores.oof = oof  # read by stage_fill; the return value stays (scores, c)
    return out.reset_index(drop=True), c


# ---- E10: scores for unknown commits, and population shares ---------------------------------------
def score_unknowns(df: pd.DataFrame, d_b: pd.DataFrame, p_oof_b: np.ndarray, B: int = 200, seed: int = 0):
    """Design B's chance of AI for every unknown Python commit, with a 95% interval.

    Commits before 2025 are scored too but flagged out of scope (docs/09).
    """
    from .score import bootstrap_scores, calibrator
    w = training_weights(d_b, "y", agent_col="agent")
    m, iso = calibrator(d_b[FEATURES], d_b["y"], w, d_b["full_name"], seed=seed, calib_w=np.ones(len(d_b)))
    _, c = pu_correct(p_oof_b, d_b["y"].to_numpy())

    def transform(raw):
        return np.clip(iso.predict(raw) / c, 0.0, 1.0)

    unk = df[df["label"] == "unknown"]
    p = transform(m.predict_proba(unk[FEATURES])[:, 1])
    lo, mid, hi = bootstrap_scores(d_b[FEATURES], d_b["y"], w, d_b["full_name"], unk[FEATURES], B=B, seed=seed,
                                   transform=transform)
    cols = ["full_name", "commit_sha", "sample", "when", "year", "quarter"]
    out = unk[cols].assign(p_ai=p, lo=lo, mid=mid, hi=hi, in_scope=(unk["when"] >= AI_ERA).to_numpy())
    return out, c


def population_share(d: pd.DataFrame, repos: pd.DataFrame, by: str = "year", B: int = 1000, seed: int = 0):
    """Share of AI among non-bot Python commits, run 2 only, each repository weighted 1 / p_selection.

    declared_share counts declared AI only (the floor); ai_share adds each
    unknown commit's p_ai. Intervals resample whole repositories.
    """
    d = d[(d["sample"] == "run2") & d["label"].isin(["declared_ai", "unknown"])].copy()
    d["a"] = np.where(d["label"] == "declared_ai", 1.0, d["p_ai"].fillna(0.0))
    d["dec"] = (d["label"] == "declared_ai").astype(float)
    dw = (1.0 / repos.set_index("full_name")["p_selection"])
    per = d.groupby([by, "full_name"]).agg(a=("a", "sum"), dec=("dec", "sum"), n=("a", "size")).reset_index()
    per["dw"] = per["full_name"].map(dw)
    assert per["dw"].notna().all(), "a run 2 repository without a selection chance"
    rows = []
    rng = np.random.default_rng(seed)
    for key, g in per.groupby(by):
        est = lambda t: ((t.dw * t.a).sum() / (t.dw * t.n).sum(), (t.dw * t.dec).sum() / (t.dw * t.n).sum())
        ai, dec = est(g)
        boots = np.array([est(g.iloc[rng.integers(0, len(g), len(g))]) for _ in range(B)])
        lo, hi = np.percentile(boots, [2.5, 97.5], axis=0)
        rows.append({by: key, "repositories": len(g), "commits": int(g.n.sum()), "declared_share": dec,
                     "declared_lo": lo[1], "declared_hi": hi[1], "ai_share": ai, "ai_lo": lo[0], "ai_hi": hi[0]})
    return pd.DataFrame(rows)
