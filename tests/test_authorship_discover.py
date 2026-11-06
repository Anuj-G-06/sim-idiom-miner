"""Frequency discovery of marks the catalogue misses (docs/09, E9)."""
import pathlib
import sys

import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sim_miner.authorship.discover import recurring_marks  # noqa: E402
from sim_miner.corpus.authorship import load_params  # noqa: E402

P = load_params()
T2025, T2015 = 1_740_000_000, 1_420_000_000


def _c(repo, ts, coauthors=(), name="Ada", email="ada@x", msg="Fix"):
    return {"full_name": repo, "author_timestamp": ts, "author_name": name, "author_email": email,
            "coauthors": list(coauthors), "message": msg}


def test_recurring_new_identities_are_listed_with_repos_commits_and_first_date():
    rows = [_c(r, T2025, ["Codex <noreply@openai.com>"]) for r in "abc"]           # missed, 3 repos
    rows += [_c(r, T2025, ["Claude <noreply@anthropic.com>"]) for r in "abc"]       # caught already
    rows += [_c(r, T2025, ["Bob <bob@x>"]) for r in "ab"]                           # only 2 repos
    rows += [_c(r, T2015 if r == "a" else T2025, ["Old Friend <old@x>"]) for r in "abc"]  # seen pre-2021
    rows += [_c("a", T2025, ["Codex <noreply@openai.com>", "Codex gpt-6 <noreply@openai.com>"])]  # one commit
    out = recurring_marks(pd.DataFrame(rows), P, min_repos=3)
    got = out.set_index("key")
    assert list(got.index) == ["noreply@openai.com"]
    assert got.loc["noreply@openai.com", "repositories"] == 3
    assert got.loc["noreply@openai.com", "commits"] == 4  # commits, not trailer lines
    assert got.loc["noreply@openai.com", "kind"] == "co-author"


def test_one_frame_per_repository_gives_the_same_list():
    rows = [_c(r, T2025, ["Codex <noreply@openai.com>"]) for r in "abc"] + [_c("a", T2025, ["Bob <bob@x>"])]
    df = pd.DataFrame(rows)
    whole = recurring_marks(df, P, min_repos=3)
    parts = recurring_marks((g for _, g in df.groupby("full_name")), P, min_repos=3)
    pd.testing.assert_frame_equal(whole, parts)


def test_trailer_lines_are_counted_too():
    # distinct authors, so only the line recurs across the three repositories
    rows = [_c(r, T2025, name=r, email=r + "@x", msg="Fix\n\nAssisted-by: Robo 9") for r in "abc"]
    out = recurring_marks(pd.DataFrame(rows), P, min_repos=3)
    assert out["key"].tolist() == ["Assisted-by: Robo 9"]
