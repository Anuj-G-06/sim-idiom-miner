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


def test_the_masking_check_reads_whole_words():
    from sim_miner.authorship.dataset import _assert_masked
    _assert_masked(pd.Series(["docs can be regenerated without re-running", "a stand-by node"]), P)
    for leak in ("Fix it Generated with TOOL", "x co-authored-by y", "Assisted-by TOOL"):
        with pytest.raises(AssertionError):
            _assert_masked(pd.Series([leak]), P)


def test_every_catalogue_entry_names_an_agent():
    m = P["marks"]
    entries = (m["coauthor_or_author_email"] + m["coauthor_or_author_name"] + m["author_name_suffix"]
               + m["lines"] + m["merge_branch_prefix"] + m["github_logins"])
    assert sorted(set(entries) - set(AGENT_OF)) == []


def _commit(sha, repo="o/r", ts=1_750_000_000, msg="Fix it", coauthors=(), py=True, name="Ada", email="a@x"):
    return {"full_name": repo, "commit_sha": sha, "author_timestamp": ts, "committer_timestamp": ts,
            "author_name": name, "author_email": email, "message": msg, "subject": msg.split("\n")[0],
            "coauthors": list(coauthors), "via_merge": None, "via_merge_subject": None, "changes_py": py}


def _churn(sha, repo="o/r", lines=10):
    return {"full_name": repo, "commit_sha": sha, "files_changed": 2, "files_added": 0, "files_deleted": 0,
            "lines_added": lines, "lines_deleted": 1, "py_files_changed": 1, "py_lines_added": lines,
            "py_lines_deleted": 1, "test_files_changed": 0, "binary_files_changed": 0}


def test_streaming_build_equals_the_in_memory_build(tmp_path):
    import json
    from sim_miner.authorship.dataset import build_streaming
    claude = "Add x\n\nCo-Authored-By: Claude <noreply@anthropic.com>"
    pilot = [_commit("1", repo="a/r", msg=claude, coauthors=["Claude <noreply@anthropic.com>"]),
             _commit("2", repo="a/r", ts=1_500_000_000), _commit("3", repo="a/r", ts=1_500_000_000),  # rebased copy
             _commit("4", repo="a/r", ts=1_600_000_000, msg="Tune")]
    run2 = [_commit("4", repo="b/fork", ts=1_600_000_000, msg="Tune"),  # the same commit id in a fork
            _commit("5", repo="b/fork", ts=1_600_000_000, msg="Tune"),  # and a copy of it under a new id
            _commit("6", repo="b/fork", ts=1_700_000_000, msg="Later"),
            _commit("1", repo="a/r", msg=claude, coauthors=["Claude <noreply@anthropic.com>"])]  # a/r again: dropped
    for name, rows in (("pilot", pilot), ("run2", run2)):
        d = tmp_path / name / "r"
        d.mkdir(parents=True)
        repos = sorted({r["full_name"] for r in rows})
        for repo in repos:
            slug = repo.replace("/", "__")
            mine = [r for r in rows if r["full_name"] == repo]
            (d / f"{slug}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in mine), encoding="utf-8")
            (d / f"{slug}.churn.jsonl").write_text(
                "".join(json.dumps(_churn(r["commit_sha"], repo)) + "\n" for r in mine), encoding="utf-8")
        (tmp_path / name / "repos.jsonl").write_text(
            "".join(json.dumps({"full_name": r}) + "\n" for r in repos), encoding="utf-8")
    streamed, srep = build_streaming({"pilot": tmp_path / "pilot", "run2": tmp_path / "run2"}, P)
    # the in-memory build on the same commits, after keeping a/r from the pilot only
    commits = pd.DataFrame([{**r, "sample": "pilot"} for r in pilot] +
                           [{**r, "sample": "run2"} for r in run2 if r["full_name"] != "a/r"])
    churn = pd.DataFrame([_churn(r["commit_sha"], r["full_name"]) for r in pilot + run2]).drop_duplicates()
    built, brep = build(commits, churn, P)
    key = ["full_name", "commit_sha"]
    cols = [c for c in streamed.columns if c in built.columns]
    a = streamed[cols].sort_values(key).reset_index(drop=True)
    b = built[cols].sort_values(key).reset_index(drop=True)
    pd.testing.assert_frame_equal(a, b, check_dtype=False)
    assert sorted(zip(a.full_name, a.commit_sha)) == [("a/r", "1"), ("a/r", "2"), ("a/r", "4"), ("b/fork", "6")]
    assert srep["repositories_in_two_samples"] == 1
    assert srep["dedupe_shared_commit_ids"] == brep["dedupe_shared_commit_ids"] == 1
    assert srep["dedupe_rebased_copies"] == brep["dedupe_rebased_copies"] == 2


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
