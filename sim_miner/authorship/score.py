"""Training and testing the tier 3 authorship score (docs/09).

The settings are fixed in docs/09 and never tuned on test data: gradient-boosted
trees with 300 iterations, learning rate 0.06, 31 leaves and an L2 penalty of
1.0. Folds hold out whole repositories, and calibration is nested inside them,
so no test commit ever informs the model or the calibration that scores it.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import average_precision_score, roc_auc_score

SETTINGS = dict(max_iter=300, learning_rate=0.06, max_leaf_nodes=31, l2_regularization=1.0)


def model(seed: int = 0, **overrides) -> HistGradientBoostingClassifier:
    return HistGradientBoostingClassifier(**{**SETTINGS, **overrides}, random_state=seed)


def group_folds(groups, k: int, seed: int = 0) -> np.ndarray:
    """A fold id per row, with every repository whole in one fold.

    Repositories are shuffled (seeded), then dealt largest first to the fold
    with the fewest rows, so folds come out close in size.
    """
    groups = np.asarray(groups)
    uniq, inverse, counts = np.unique(groups, return_inverse=True, return_counts=True)
    rng = np.random.default_rng(seed)
    shuffled = rng.permutation(len(uniq))
    order = shuffled[np.argsort(-counts[shuffled], kind="stable")]
    load = np.zeros(k)
    fold_of = np.empty(len(uniq), dtype=int)
    for g in order:
        f = int(np.argmin(load))
        fold_of[g] = f
        load[f] += counts[g]
    return fold_of[inverse]


def weighted_auc(y, p, w=None) -> float:
    return float(roc_auc_score(y, p, sample_weight=w))


def weighted_pr_auc(y, p, w=None) -> float:
    return float(average_precision_score(y, p, sample_weight=w))


def brier(y, p, w=None) -> float:
    w = np.ones(len(y)) if w is None else np.asarray(w, float)
    return float(np.sum(w * (np.asarray(p) - np.asarray(y)) ** 2) / w.sum())


def brier_base(y, w=None) -> float:
    """The Brier score of always predicting the (weighted) share of positives."""
    w = np.ones(len(y)) if w is None else np.asarray(w, float)
    rate = np.sum(w * np.asarray(y)) / w.sum()
    return brier(y, np.full(len(y), rate), w)


def precision_recall_at(y, p, threshold: float) -> tuple[float, float]:
    y, flag = np.asarray(y), np.asarray(p) >= threshold
    tp = np.sum(flag & (y == 1))
    return (tp / flag.sum() if flag.sum() else np.nan), (tp / (y == 1).sum() if (y == 1).sum() else np.nan)


def precision_at_share(y, p) -> float:
    """Precision when as many commits are flagged as there are positives (equal to recall)."""
    y = np.asarray(y)
    k = int((y == 1).sum())
    if k == 0:
        return np.nan
    top = np.argsort(-np.asarray(p), kind="stable")[:k]
    return float((y[top] == 1).mean())


def pu_correct(g, s, w=None) -> tuple[np.ndarray, float]:
    """Elkan and Noto (KDD 2008): P(AI | x) = P(marked | x) / c.

    c, the share of AI commits that carry a mark, is the mean of g over marked
    commits; g must be calibrated and out of fold.
    """
    g, s = np.asarray(g, float), np.asarray(s)
    w = np.ones(len(g)) if w is None else np.asarray(w, float)
    c = float(np.sum(w * g * (s == 1)) / np.sum(w * (s == 1)))
    return np.clip(g / c, 0.0, 1.0), c


def matched_pair_auc(y, p, strata) -> tuple[float, int]:
    """AUC over positive and negative pairs that share a stratum (repository, quarter, size)."""
    df = pd.DataFrame({"y": np.asarray(y), "p": np.asarray(p), "k": np.asarray(strata)})
    wins, pairs = 0.0, 0
    for _, g in df.groupby("k", sort=False):
        pos, neg = g.loc[g.y == 1, "p"].to_numpy(), g.loc[g.y == 0, "p"].to_numpy()
        if len(pos) == 0 or len(neg) == 0:
            continue
        # Mann-Whitney: wins counted through ranks, ties as half
        both = np.concatenate([pos, neg])
        ranks = pd.Series(both).rank(method="average").to_numpy()
        u = ranks[: len(pos)].sum() - len(pos) * (len(pos) + 1) / 2
        wins += u
        pairs += len(pos) * len(neg)
    return (wins / pairs if pairs else np.nan), pairs


def leave_agent_out_splits(df: pd.DataFrame, label_col: str, agent_col: str, group_col: str = "full_name",
                           min_commits: int = 20, min_repos: int = 2):
    """(agent, (train_index, test_index)) for each agent with enough commits and repositories.

    Every repository the held-out agent appears in leaves training entirely
    (Horikawa et al.'s protocol). The test set is that agent's commits and the
    negatives of those repositories.
    """
    pos = df[df[label_col] == 1]
    for agent, sub in pos.groupby(agent_col):
        repos = set(sub[group_col])
        if len(sub) < min_commits or len(repos) < min_repos:
            continue
        in_repos = df[group_col].isin(repos)
        train = df.index[~in_repos & ~(df[agent_col] == agent)]
        test = df.index[in_repos & ((df[agent_col] == agent) | (df[label_col] == 0))]
        yield agent, (train, test)


def _fit(X, y, w, seed, **overrides):
    m = model(seed, **overrides)
    m.fit(X, y, sample_weight=w)
    return m


def calibrated_oof(X, y, w, groups, folds: int = 5, seed: int = 0, calib_w=None, **overrides) -> np.ndarray:
    """Out-of-fold scores, calibrated by isotonic regression fitted inside each training fold.

    For each held-out fold, the training repositories are split again; the
    inner out-of-fold scores fit the isotonic map, and a model on the whole
    training part scores the held-out fold through it.
    """
    X = X.reset_index(drop=True) if isinstance(X, pd.DataFrame) else X
    y, w, groups = np.asarray(y), np.asarray(w, float), np.asarray(groups)
    cw = w if calib_w is None else np.asarray(calib_w, float)
    fold = group_folds(groups, folds, seed)
    out = np.empty(len(y))
    for f in range(folds):
        tr, te = np.flatnonzero(fold != f), np.flatnonzero(fold == f)
        inner = group_folds(groups[tr], folds, seed + 1)
        raw = np.empty(len(tr))
        for g in range(folds):
            a, b = tr[inner != g], tr[inner == g]
            raw[inner == g] = _fit(_rows(X, a), y[a], w[a], seed, **overrides).predict_proba(_rows(X, b))[:, 1]
        iso = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip").fit(raw, y[tr], sample_weight=cw[tr])
        m = _fit(_rows(X, tr), y[tr], w[tr], seed, **overrides)
        out[te] = iso.predict(m.predict_proba(_rows(X, te))[:, 1])
    return out


def raw_oof(X, y, w, groups, folds: int = 5, seed: int = 0, fit=None) -> np.ndarray:
    """Out-of-fold scores without calibration, for ranking metrics and challengers.

    `fit(X_train, y_train, w_train)` returns an object with predict_proba;
    by default the fixed gradient-boosted trees.
    """
    X = X.reset_index(drop=True) if isinstance(X, pd.DataFrame) else X
    y, w = np.asarray(y), np.asarray(w, float)
    fit = fit or (lambda a, b, c: _fit(a, b, c, seed))
    fold = group_folds(groups, folds, seed)
    out = np.empty(len(y))
    for f in range(folds):
        tr, te = np.flatnonzero(fold != f), np.flatnonzero(fold == f)
        out[te] = fit(_rows(X, tr), y[tr], w[tr]).predict_proba(_rows(X, te))[:, 1]
    return out


def _rows(X, idx):
    return X.iloc[idx] if isinstance(X, pd.DataFrame) else X[idx]


def calibrator(X, y, w, groups, folds: int = 5, seed: int = 0, calib_w=None, **overrides):
    """The final model and its isotonic map: the map is fitted on out-of-fold scores of all training rows."""
    raw = raw_oof(X, y, w, groups, folds=folds, seed=seed,
                  fit=lambda a, b, c: _fit(a, b, c, seed, **overrides))
    cw = np.asarray(w, float) if calib_w is None else np.asarray(calib_w, float)
    iso = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip").fit(raw, np.asarray(y), sample_weight=cw)
    return _fit(X, np.asarray(y), np.asarray(w, float), seed, **overrides), iso


def bootstrap_scores(X, y, w, groups, X_score, B: int = 200, seed: int = 0, transform=None, **overrides):
    """(2.5th percentile, median, 97.5th percentile) of each scored commit's score over B refits.

    Each refit trains on a resample of whole repositories, a repository drawn k
    times counting k times. `transform` maps a raw score to the reported one
    (the calibration map, and for design B the division by c); it is held
    fixed across refits, so the interval shows how much the model varies.
    """
    X = X.reset_index(drop=True) if isinstance(X, pd.DataFrame) else X
    y, w, groups = np.asarray(y), np.asarray(w, float), np.asarray(groups)
    uniq, inverse = np.unique(groups, return_inverse=True)
    rng = np.random.default_rng(seed)
    draws = np.empty((B, len(X_score)))
    for b in range(B):
        times = np.bincount(rng.integers(0, len(uniq), len(uniq)), minlength=len(uniq))[inverse]
        keep = np.flatnonzero(times > 0)
        m = _fit(_rows(X, keep), y[keep], w[keep] * times[keep], seed + b, **overrides)
        raw = m.predict_proba(X_score)[:, 1]
        draws[b] = transform(raw) if transform else raw
    lo, mid, hi = np.percentile(draws, [2.5, 50, 97.5], axis=0)
    return lo, mid, hi


def repo_bootstrap(y, p, w, groups, metric, B: int = 1000, seed: int = 0) -> tuple[float, float]:
    """95% interval of metric(y, p, w) over resamples of whole repositories."""
    y, p, w, groups = map(np.asarray, (y, p, w, groups))
    uniq, inverse = np.unique(groups, return_inverse=True)
    members = [np.flatnonzero(inverse == i) for i in range(len(uniq))]
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(B):
        pick = rng.integers(0, len(uniq), len(uniq))
        idx = np.concatenate([members[i] for i in pick])
        if len(np.unique(y[idx])) < 2:
            continue
        vals.append(metric(y[idx], p[idx], w[idx]))
    # When most resamples hold a single class, the remaining ones are not a fair sample: no interval.
    if len(vals) < 0.9 * B:
        return float("nan"), float("nan")
    return float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))
