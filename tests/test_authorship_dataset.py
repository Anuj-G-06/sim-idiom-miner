"""The tier 3 training table (docs/09): labels, deduplication, line counts, masking."""
import pathlib
import sys

import pandas as pd
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sim_miner.authorship.dataset import AGENT_OF, build  # noqa: E402
from sim_miner.corpus.authorship import load_params  # noqa: E402

P = load_params()


def test_every_catalogue_entry_names_an_agent():
    m = P["marks"]
    entries = (m["coauthor_or_author_email"] + m["coauthor_or_author_name"] + m["author_name_suffix"]
               + m["lines"] + m["merge_branch_prefix"])
    assert sorted(set(entries) - set(AGENT_OF)) == []


def _commit(sha, repo="o/r", ts=1_750_000_000, msg="Fix it", coauthors=(), py=True, name="Ada", email="a@x"):
    return {"full_name": repo, "commit_sha": sha, "author_timestamp": ts, "committer_timestamp": ts,
            "author_name": name, "author_email": email, "message": msg, "subject": msg.split("\n")[0],
            "coauthors": list(coauthors), "via_merge": None, "via_merge_subject": None, "changes_py": py}


def _churn(sha, repo="o/r", lines=10):
    return {"full_name": repo, "commit_sha": sha, "files_changed": 2, "files_added": 0, "files_deleted": 0,
            "lines_added": lines, "lines_deleted": 1, "py_files_changed": 1, "py_lines_added": lines,
            "py_lines_deleted": 1, "test_files_changed": 0, "binary_files_changed": 0}


def test_build_labels_dedupes_joins_and_masks():
    claude = "Add x\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
    commits = pd.DataFrame([
        _commit("1", msg=claude, coauthors=["Claude Opus 5.5 <noreply@anthropic.com>"]),
        _commit("2", ts=1_500_000_000),                       # 2017: human era
        _commit("3", ts=1_500_000_000),                       # a rebased copy of 2
        _commit("4", py=False),                               # no Python: not a unit
        _commit("5", ts=10),                                  # 1970: implausible
        _commit("6", name="dependabot[bot]", email="1+dependabot[bot]@users.noreply.github.com"),
    ])
    churn = pd.DataFrame([_churn(s) for s in "123456"])
    df, report = build(commits, churn, P)
    assert report["python_commits"] == 5 and report["implausible_dates"] == 1
    assert report["dedupe_rebased_copies"] == 1
    got = df.set_index("commit_sha")
    assert got.loc["1", "label"] == "declared_ai" and got.loc["1", "agent"] == "Claude Code"
    assert got.loc["2", "label"] == "human_era" and pd.isna(got.loc["2", "agent"])
    assert got.loc["6", "label"] == "bot"
    assert "anthropic" not in got.loc["1", "masked"].lower()
    assert got.loc["1", "msg_words"] == 2  # "Add x": the trailer is gone
    assert got.loc["1", "lines_per_file"] == pytest.approx(11 / 2)
