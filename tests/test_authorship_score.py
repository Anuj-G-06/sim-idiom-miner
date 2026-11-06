"""Training and testing the tier 3 authorship score (docs/09)."""
import pathlib
import sys

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import roc_auc_score

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sim_miner.authorship.score import (  # noqa: E402
    calibrated_oof, group_folds, leave_agent_out_splits, matched_pair_auc, pu_correct, weighted_auc,
)


def test_folds_never_split_a_repository():
    groups = np.repeat([f"r{i}" for i in range(23)], np.arange(1, 24))
    f = group_folds(groups, 5, seed=0)
    for g in np.unique(groups):
        assert len(set(f[groups == g])) == 1
    assert set(f) == {0, 1, 2, 3, 4}
    assert (group_folds(groups, 5, seed=0) == f).all()  # deterministic


def test_weighted_auc_matches_sklearn():
    rng = np.random.default_rng(0)
    y = rng.integers(0, 2, 200)
    p = rng.random(200) + y * 0.3
    w = rng.random(200)
    assert weighted_auc(y, p, w) == pytest.approx(roc_auc_score(y, p, sample_weight=w))


def test_pu_correction_divides_by_the_labelled_share_of_positives():
    g = np.array([0.5, 0.5, 0.2, 0.9])
    s = np.array([1, 1, 0, 0])
    p, c = pu_correct(g, s, np.ones(4))
    assert c == pytest.approx(0.5)
    assert p.tolist() == pytest.approx([1.0, 1.0, 0.4, 1.0])


def test_matched_pairs_compare_only_within_a_stratum():
    df = pd.DataFrame({"y": [1, 0, 1, 0, 0], "p": [0.9, 0.1, 0.2, 0.8, 0.95], "k": ["a", "a", "b", "b", "c"]})
    auc, n = matched_pair_auc(df["y"], df["p"], df["k"])
    assert n == 2 and auc == pytest.approx(0.5)  # a: positive wins, b: negative wins; c has no positive


def test_leave_agent_out_keeps_the_agents_repositories_out_of_training():
    df = pd.DataFrame({
        "full_name": ["a", "a", "b", "b", "c", "c", "d"],
        "y": [1, 0, 1, 0, 1, 0, 0],
        "agent": ["Copilot", None, "Copilot", None, "Claude Code", None, None],
    })
    splits = dict(leave_agent_out_splits(df, "y", "agent", min_commits=1, min_repos=2))
    assert set(splits) == {"Copilot"}  # Claude Code is in one repository only
    train, test = splits["Copilot"]
    assert set(df.loc[train, "full_name"]) == {"c", "d"}
    assert set(df.loc[test, "full_name"]) == {"a", "b"}
    assert df.loc[test, "agent"].isin(["Copilot", None]).all()


def test_repo_bootstrap_is_nan_when_resamples_rarely_hold_both_classes():
    from sim_miner.authorship.score import repo_bootstrap
    # one repository of positives, one of negatives: half the resamples hold a single class
    y = np.array([1, 1, 0, 0])
    lo, hi = repo_bootstrap(y, np.array([0.9, 0.8, 0.1, 0.2]), np.ones(4), np.array(["a", "a", "b", "b"]),
                            weighted_auc, B=200, seed=0)
    assert np.isnan(lo) and np.isnan(hi)


def test_bootstrap_intervals_bracket_the_score_and_respect_repositories():
    from sim_miner.authorship.score import bootstrap_scores
    rng = np.random.default_rng(2)
    n = 1500
    groups = rng.integers(0, 30, n).astype(str)
    y = rng.integers(0, 2, n)
    X = pd.DataFrame({"a": rng.normal(y * 1.5, 1.0), "b": rng.normal(0, 1, n)})
    Xs = pd.DataFrame({"a": [-2.0, 0.75, 3.0], "b": [0.0, 0.0, 0.0]})
    lo, mid, hi = bootstrap_scores(X, y, np.ones(n), groups, Xs, B=20, seed=0, transform=lambda p: p, max_iter=40)
    assert np.all(lo <= mid) and np.all(mid <= hi)
    assert mid[0] < mid[1] < mid[2]
    assert np.all((lo >= 0) & (hi <= 1))


def test_calibrated_scores_separate_learnable_classes_and_stay_in_range():
    rng = np.random.default_rng(1)
    n = 3000
    groups = rng.integers(0, 60, n).astype(str)
    y = rng.integers(0, 2, n)
    X = pd.DataFrame({"a": rng.normal(y * 1.5, 1.0), "b": rng.normal(0, 1, n)})
    w = np.ones(n)
    p = calibrated_oof(X, y, w, groups, folds=5, seed=0, max_iter=60)
    assert np.all((p >= 0) & (p <= 1))
    assert weighted_auc(y, p, w) > 0.8
    # calibration: the mean score is close to the share of positives
    assert abs(p.mean() - y.mean()) < 0.05
