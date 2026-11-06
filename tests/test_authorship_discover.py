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
    rows = [_c(r, T2025, ["Robo <robo@tool.dev>"]) for r in "abc"]                 # missed, 3 repos
    rows += [_c(r, T2025, ["Claude <noreply@anthropic.com>"]) for r in "abc"]       # caught already
    rows += [_c(r, T2025, ["Bob <bob@x>"]) for r in "ab"]                           # only 2 repos
    rows += [_c(r, T2015 if r == "a" else T2025, ["Old Friend <old@x>"]) for r in "abc"]  # seen pre-2021
    rows += [_c("a", T2025, ["Robo <robo@tool.dev>", "Robo v2 <robo@tool.dev>"])]        # one commit
    out = recurring_marks(pd.DataFrame(rows), P, min_repos=3)
    got = out.set_index("key")
    assert list(got.index) == ["robo@tool.dev"]
    assert got.loc["robo@tool.dev", "repositories"] == 3
    assert got.loc["robo@tool.dev", "commits"] == 4  # commits, not trailer lines
    assert got.loc["robo@tool.dev", "kind"] == "co-author"


def test_one_frame_per_repository_gives_the_same_list():
    rows = [_c(r, T2025, ["Robo <robo@tool.dev>"]) for r in "abc"] + [_c("a", T2025, ["Bob <bob@x>"])]
    df = pd.DataFrame(rows)
    whole = recurring_marks(df, P, min_repos=3)
    parts = recurring_marks((g for _, g in df.groupby("full_name")), P, min_repos=3)
    pd.testing.assert_frame_equal(whole, parts)


def test_one_caught_spelling_does_not_hide_a_missed_one():
    # found 2026-11-05: Devin's account appeared as both "devin-ai-integration[bot]" (caught) and "Devin AI"
    # (missed) at the same address, and the first spelling seen decided for both
    rows = [_c(r, T2025, ["Claude <tool@x.com>"]) for r in "abc"]      # caught by name
    rows += [_c(r, T2025, ["Robo <tool@x.com>"]) for r in "abc"]       # same address, missed
    out = recurring_marks(pd.DataFrame(rows), P, min_repos=3).set_index("key")
    assert "tool@x.com" in out.index
    assert out.loc["tool@x.com", "commits"] == 3  # only the missed commits count
    assert out.loc["tool@x.com", "example"] == "Robo <tool@x.com>"


def test_trailer_lines_are_counted_too():
    # distinct authors, so only the line recurs across the three repositories
    rows = [_c(r, T2025, name=r, email=r + "@x", msg="Fix\n\nAssisted-by: Robo 9") for r in "abc"]
    out = recurring_marks(pd.DataFrame(rows), P, min_repos=3)
    assert out["key"].tolist() == ["Assisted-by: Robo 9"]
