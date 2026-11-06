"""The tier 3 experiments end to end on synthetic commits (docs/09)."""
import pathlib
import sys

import numpy as np
import pandas as pd
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sim_miner.authorship import experiments as ex  # noqa: E402

CUT = pd.Timestamp("2021-06-29")


@pytest.fixture(scope="module")
def df():
    rng = np.random.default_rng(0)
    rows = []
    for r in range(40):
        repo = f"o/r{r:02d}"
        for _ in range(60):  # human era
            rows.append((repo, pd.Timestamp("2012-01-01") + pd.Timedelta(days=int(rng.integers(0, 3300))), "human_era", None))
        for _ in range(40):  # unknown, 2025 on
            rows.append((repo, pd.Timestamp("2025-01-01") + pd.Timedelta(days=int(rng.integers(0, 600))), "unknown", None))
        agent = "Claude Code" if r % 2 else ("Copilot" if r % 4 == 0 else None)
        if agent:
            for _ in range(25):
                rows.append((repo, pd.Timestamp("2025-01-01") + pd.Timedelta(days=int(rng.integers(0, 600))),
                             "declared_ai", agent))
    d = pd.DataFrame(rows, columns=["full_name", "when", "label", "agent"])
    ai = (d["label"] == "declared_ai").to_numpy()
    n = len(d)
    for c in ex.FEATURES:
        d[c] = rng.normal(0, 1, n)
    d["msg_words"] = rng.normal(10, 3, n) + ai * 8
    d["lines_added"] = rng.normal(30, 10, n) + ai * 20
    d["files_changed"] = rng.integers(1, 6, n) + ai * 2
    d["masked"] = np.where(ai, "summary changes test plan refactor", "fix typo update")
    d["commit_sha"] = [f"{i:07d}" for i in range(n)]
    d["quarter"] = d["when"].dt.to_period("Q").dt.start_time
    d["year"] = d["when"].dt.year
    return d


def test_the_analysis_window_starts_in_2020(df):
    w = ex.in_window(df)
    assert (w["when"] >= pd.Timestamp("2020-01-01")).all()
    assert len(w) == int((df["when"] >= pd.Timestamp("2020-01-01")).sum())


def test_designs_hold_the_right_commits(df):
    a = ex.design_a(df, CUT)
    assert set(a.loc[a.y == 0, "label"]) == {"human_era"} and (a.loc[a.y == 0, "when"] < CUT).all()
    assert a.groupby("full_name").apply(lambda g: (g.y == 0).sum()).max() <= ex.NEG_PER_REPO
    b = ex.design_b(df)
    assert (b["when"] >= ex.AI_ERA).all() and set(b["label"]) == {"declared_ai", "unknown"}


def test_the_preregistered_test_runs_and_finds_a_planted_signal(df):
    for design in ("A", "B"):
        d = ex.design_a(df, CUT) if design == "A" else ex.design_b(df)
        held, p = ex.heldout_repos(d, design)
        assert held["auc"] > 0.8 and held["auc_ci"][0] <= held["auc"] <= held["auc_ci"][1]
        assert np.all((p >= 0) & (p <= 1)) and len(p) == len(d)
        lao = ex.leave_agent_out(d)
        assert set(lao["agent"]) == {"Claude Code", "Copilot"}
        late = ex.later_quarters(d, design)
        assert len(late) >= 1 and late["auc"].between(0, 1).all()
        v = ex.verdict(held, lao, late)
        assert set(v) == {"heldout_repo_auc", "leave_agent_out_auc", "later_quarter_auc", "brier_beats_base_rate",
                          "passes"}
        assert 0.5 < ex.size_matched(d, p, design)["auc"] <= 1


def test_verdict_needs_every_check():
    held = {"auc": 0.8, "brier": 0.1, "brier_base": 0.2}
    lao = pd.DataFrame({"agent": ["Claude Code", "Copilot"], "auc": [0.71, 0.69]})
    late = pd.DataFrame({"test_positives": [300, 100], "auc": [0.72, 0.5]})
    v = ex.verdict(held, lao, late)
    assert v["later_quarter_auc"] is True  # the cutoff with 100 positives does not count
    assert v["leave_agent_out_auc"] is False and v["passes"] is False


def test_population_share_weights_repositories_by_their_draw_chance():
    d = pd.DataFrame({
        "full_name": ["a", "a", "b", "b", "b", "b"],
        "label": ["declared_ai", "unknown", "unknown", "unknown", "unknown", "unknown"],
        "year": [2025] * 6, "sample": ["run2"] * 6,
        "p_ai": [np.nan, 0.5, 0.0, 0.0, 0.0, 0.0],
    })
    repos = pd.DataFrame({"full_name": ["a", "b"], "p_selection": [0.5, 0.1]})  # weights 2 and 10
    out = ex.population_share(d, repos, B=50).set_index("year")
    # floor: (2 * 1) / (2 * 2 + 10 * 4) = 2 / 44; estimate: (2 * 1.5) / 44 = 3 / 44
    assert out.loc[2025, "declared_share"] == pytest.approx(2 / 44)
    assert out.loc[2025, "ai_share"] == pytest.approx(3 / 44)


def test_fill_scores_every_unknown_commit_with_both_designs(df):
    scores, c = ex.fill_scores(df, CUT)
    unknown = df[df["label"] == "unknown"]
    assert len(scores) == len(unknown) and set(scores["commit_sha"]) == set(unknown["commit_sha"])
    for col in ("p_a", "p_b"):
        assert scores[col].between(0, 1).all()
    assert 0 < c <= 1
    assert (scores["in_scope_b"] == (scores["when"] >= ex.AI_ERA)).all()


def test_exploratory_experiments_run(df):
    a = ex.design_a(df, CUT)
    by_year = ex.human_era_scores_by_year(df, a, CUT)
    assert by_year["year"].between(2012, 2021).all() and by_year["mean"].between(0, 1).all()
    assert set(ex.ablations(a)["inputs"]) >= {"all", "baseline (3 inputs)", "without message"}
    assert len(ex.weighting(a)) == 4
    t = ex.text_challenger(a)
    assert t["heldout_repo_auc"] > 0.9
    pu, c = ex.pu_scores(ex.design_b(df), np.full(len(ex.design_b(df)), 0.2))
    assert c == pytest.approx(0.2) and np.allclose(pu, 1.0)
