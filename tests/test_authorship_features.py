"""Inputs, deduplication and weights for the tier 3 authorship score (docs/09)."""
import pathlib
import sys

import numpy as np
import pandas as pd
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sim_miner.authorship.features import (  # noqa: E402
    add_relative, add_timing, dedupe, mask_message, message_features, training_weights,
)

CLAUDE_MSG = """Add retry to the fetcher

## Summary
- retry on 5xx
- back off exponentially

## Test plan
- `pytest tests/test_fetch.py`

\U0001F916 Generated with [Claude Code](https://claude.com/claude-code)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Signed-off-by: Ada <ada@example.com>"""


def test_masking_removes_every_mark_and_tool_name():
    m = mask_message(CLAUDE_MSG)
    low = m.lower()
    for gone in ("co-authored-by", "signed-off-by", "generated with", "claude", "anthropic", "noreply"):
        assert gone not in low, gone
    assert m.startswith("Add retry to the fetcher")
    assert "- back off exponentially" in m
    m2 = mask_message("Fix parser\n\nAgent-Logs-Url: https://x\nMade-with: Cursor\n")
    assert m2.strip() == "Fix parser"
    assert mask_message("Use Copilot suggestions in cursor loop") == "Use TOOL suggestions in TOOL loop"


@pytest.mark.parametrize("message, kept", [
    # found in the full dataset: squash-merge bullets with the trailer at the end of the line
    ("* Add CHANGELOG entry Co-Authored-By: Claude Opus 4.5 <noreply@anthropic.com>", "* Add CHANGELOG entry"),
    # a literal backslash-n where a line break should be
    ("Resolve lookups\\n\\nCo-authored-by: KK1 <k@x>", "Resolve lookups\\n\\n"),
    ("Fix it Made-with: Cursor", "Fix it"),
    ("Tidy Assisted-by: OpenAI Codex", "Tidy"),
    # found next: a disclosure in prose, without the colon (ansible/awx)
    ("* fix unit tests assisted-by Claude", "* fix unit tests"),
    # but words that merely end in -by stay
    ("Keep the stand-by replica warm", "Keep the stand-by replica warm"),
])
def test_masking_cuts_trailers_wherever_they_sit(message, kept):
    assert mask_message(message) == kept


def test_message_features_count_structure():
    f = message_features(mask_message(CLAUDE_MSG))
    assert f["msg_subject_chars"] == len("Add retry to the fetcher")
    assert f["msg_bullets"] == 3
    assert f["msg_headers"] == 2
    assert f["msg_sections"] == 2
    assert f["msg_code_fences"] == 0
    assert f["msg_conventional"] == 0
    assert f["msg_has_body"] == 1
    g = message_features("fix(io): close file\n\n```py\nx\n```")
    assert g["msg_conventional"] == 1 and g["msg_code_fences"] == 2
    assert g["msg_words"] == 6 and g["msg_lines"] == 5


def _df(rows):
    base = {"author_email": "a@x", "author_name": "A", "subject": "s", "author_timestamp": 0,
            "lines_added": 10, "files_changed": 1, "msg_words": 5}
    return pd.DataFrame([{**base, **r} for r in rows])


def test_dedupe_keeps_one_of_each_change_and_counts_what_it_dropped():
    df = _df([
        {"full_name": "b/r", "commit_sha": "1", "author_timestamp": 10, "subject": "x"},
        {"full_name": "a/r", "commit_sha": "1", "author_timestamp": 10, "subject": "x"},   # fork copy
        {"full_name": "a/r", "commit_sha": "2", "author_timestamp": 20, "subject": "y"},
        {"full_name": "a/r", "commit_sha": "3", "author_timestamp": 20, "subject": "y"},   # rebased copy
        {"full_name": "a/r", "commit_sha": "4", "author_timestamp": 20, "subject": "z"},
    ])
    kept, report = dedupe(df)
    assert sorted(zip(kept["full_name"], kept["commit_sha"])) == [("a/r", "1"), ("a/r", "2"), ("a/r", "4")]
    assert report == {"rows": 5, "shared_commit_ids": 1, "rebased_copies": 1, "kept": 3}


def test_timing_is_per_author_per_repository_and_capped():
    df = _df([
        {"full_name": "a/r", "commit_sha": "1", "author_timestamp": 0},
        {"full_name": "a/r", "commit_sha": "2", "author_timestamp": 600, "lines_added": 50},
        {"full_name": "a/r", "commit_sha": "3", "author_timestamp": 600 + 3 * 86400},
        {"full_name": "a/r", "commit_sha": "4", "author_timestamp": 300, "author_email": "B@x"},
        {"full_name": "b/r", "commit_sha": "5", "author_timestamp": 700},
    ])
    out = add_timing(df).set_index("commit_sha")
    assert np.isnan(out.loc["1", "gap_minutes"]) and np.isnan(out.loc["4", "gap_minutes"])
    assert np.isnan(out.loc["5", "gap_minutes"])  # another repository starts afresh
    assert out.loc["2", "gap_minutes"] == 10
    assert out.loc["2", "lines_per_minute"] == 5
    assert out.loc["3", "gap_minutes"] == 1440  # capped at a day


def test_relative_inputs_use_only_the_authors_earlier_commits():
    df = _df([
        {"full_name": "a/r", "commit_sha": "1", "author_timestamp": 1, "msg_words": 4},
        {"full_name": "a/r", "commit_sha": "2", "author_timestamp": 2, "msg_words": 8},
        {"full_name": "a/r", "commit_sha": "3", "author_timestamp": 3, "msg_words": 60},
    ])
    out = add_relative(df, ["msg_words"]).set_index("commit_sha")["rel_msg_words"]
    assert np.isnan(out["1"])
    assert out["2"] == pytest.approx(8 / (4 + 1))
    assert out["3"] == pytest.approx(60 / (6 + 1))  # median of 4 and 8, never its own 60


def test_weights_balance_classes_repositories_and_agents():
    df = pd.DataFrame({
        "full_name": ["a", "a", "a", "b", "c", "c", "d"],
        "y": [1, 1, 1, 1, 0, 0, 0],
        "agent": ["Claude Code", "Claude Code", "Claude Code", "Copilot", None, None, None],
    })
    w = training_weights(df, "y", agent_col="agent")
    assert w[df.y == 1].sum() == pytest.approx(w[df.y == 0].sum())
    # the two agents weigh the same, however many commits each has
    assert w[(df.agent == "Claude Code")].sum() == pytest.approx(w[(df.agent == "Copilot")].sum())
    # negatives: repositories c and d weigh the same
    assert w[(df.full_name == "c")].sum() == pytest.approx(w[(df.full_name == "d")].sum())
    assert w.sum() == pytest.approx(len(df))
    flat = training_weights(df, "y", scheme="none")
    assert (flat == 1).all()
