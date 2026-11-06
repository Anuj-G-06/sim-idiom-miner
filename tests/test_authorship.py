"""Who wrote a commit: the labels of criterion B6 (docs/09-ai-authorship.md).

First match wins: declared_ai, bot, human_era, unknown. Marks are read only
from fields tools write, from the author and co-authors, never the committer.
"""
import datetime as dt
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sim_miner.corpus.authorship import changes_py, label, load_params, merge_label

P = load_params()


def _row(when="2024-05-01", name="Ada", email="ada@example.com", message="Fix it",
         coauthors=(), committer=("GitHub", "noreply@github.com"), via_merge_subject=None):
    ts = int(dt.datetime.fromisoformat(when).replace(tzinfo=dt.timezone.utc).timestamp())
    return {
        "author_timestamp": ts, "author_name": name, "author_email": email,
        "committer_name": committer[0], "committer_email": committer[1],
        "message": message, "subject": message.split("\n", 1)[0],
        "coauthors": list(coauthors), "via_merge_subject": via_merge_subject,
    }


def test_the_criterion_fixes_the_dates():
    assert P["human_era_end"] == dt.date(2021, 6, 29)
    assert P["human_era_sensitivity"] == [dt.date(2022, 11, 30)]


@pytest.mark.parametrize("row, source, entry", [
    (_row(coauthors=["Claude Opus 5.5 <noreply@anthropic.com>"]), "coauthor", "noreply@anthropic.com"),
    (_row(coauthors=["Cursor <cursoragent@cursor.com>"]), "coauthor", "cursoragent@cursor.com"),
    (_row(coauthors=["aider (gpt-4o) <aider@aider.chat>"]), "coauthor", "aider@aider.chat"),
    (_row(name="copilot-swe-agent[bot]", email="198982749+Copilot@users.noreply.github.com"),
     "author", "Copilot"),  # the login in the address wins over the display name
    (_row(name="devin-ai-integration[bot]", email="158243242+devin@users.noreply.github.com"),
     "author", "devin-ai-integration"),
    (_row(name="Paul Gauthier (aider)"), "author", "(aider)"),
    (_row(message="Add parser\n\nMade-with: Cursor"), "line", "Made-with: Cursor"),
    (_row(message="Add parser\n\n\U0001F916 Generated with [Claude Code](https://claude.com/claude-code)"),
     "line", "Generated with [Claude Code]"),
    (_row(message="Fix\n\nAgent-Logs-Url: https://github.com/o/r/agent-sessions/1"),
     "line", "Agent-Logs-Url:"),
    (_row(via_merge_subject="Merge pull request #12 from o/codex/fix-parser"), "branch", "codex/"),
    (_row(via_merge_subject="Merge branch 'claude/refactor' into main"), "branch", "claude/"),
])
def test_declared_marks(row, source, entry):
    assert label(row, P) == {"label": "declared_ai", "source": source, "entry": entry}


def test_a_person_who_shares_a_tools_name_is_not_a_mark():
    # Found on the pilot: zappa/Zappa, 2016, 13 Python commits labelled declared AI while names could
    # match with more words after them. Names now match exactly.
    assert label(_row(when="2016-09-24", name="Claude Vessaz", email="claude.vessaz@safe.com"), P)["label"] == "human_era"
    assert label(_row(coauthors=["Claude Dupont <claude@example.org>"]), P)["label"] == "unknown"


def test_exact_tool_names_still_match():
    row = _row(coauthors=["Copilot Autofix powered by AI <62310815+github-advanced-security[bot]@users.noreply.github.com>"])
    assert label(row, P) == {"label": "declared_ai", "source": "coauthor", "entry": "Copilot Autofix powered by AI"}
    assert label(_row(coauthors=["Gemini 2.5 Pro <gemini@example.com>"]), P)["entry"] == "Gemini 2.5 Pro"
    assert label(_row(coauthors=["Claude <claude@zfs.local>"]), P)["entry"] == "Claude"


@pytest.mark.parametrize("row, entry", [
    # added 2026-11-05 from frequency discovery across the pilot and run 2 (docs/09, E9)
    (_row(coauthors=["Codex gpt-6-astra <noreply@openai.com>"]), "noreply@openai.com"),
    (_row(coauthors=["coderabbitai[bot] <136622811+coderabbitai[bot]@users.noreply.github.com>"]), "coderabbitai[bot]"),
    (_row(coauthors=["greptile-apps[bot] <165735046+greptile-apps[bot]@users.noreply.github.com>"]), "greptile-apps[bot]"),
    (_row(coauthors=["Kimi Code <noreply@moonshot.cn>"]), "noreply@moonshot.cn"),
    (_row(message="Fix\n\nAssisted-by: OpenAI Codex"), "Assisted-by: OpenAI Codex"),
])
def test_marks_added_after_discovery(row, entry):
    assert label(row, P)["entry"] == entry and label(row, P)["label"] == "declared_ai"


@pytest.mark.parametrize("coauthor, entry", [
    # found reading unknown commits: the login sits in the noreply address, not in the display name
    ("Devin AI <158243242+devin-ai-integration[bot]@users.noreply.github.com>", "devin-ai-integration[bot]"),
    ("Copilot App <175728472+Copilot@users.noreply.github.com>", "Copilot"),
    ("Someone <claude[bot]@users.noreply.github.com>", "claude[bot]"),
])
def test_github_logins_in_noreply_addresses_are_marks(coauthor, entry):
    assert label(_row(coauthors=[coauthor]), P) == {"label": "declared_ai", "source": "coauthor", "entry": entry}


def test_a_person_whose_login_shares_a_tool_name_is_not_a_mark():
    # display names are not unique, logins are: only the tools' own logins are listed
    assert label(_row(coauthors=["Claude Dupont <9+claude@users.noreply.github.com>"]), P)["label"] == "unknown"


def test_autofix_ci_as_coauthor_is_a_bot():
    row = _row(coauthors=["autofix-ci[bot] <114827586+autofix-ci[bot]@users.noreply.github.com>"])
    assert label(row, P) == {"label": "bot", "source": "coauthor", "entry": "autofix-ci"}


def test_an_unattributed_template_is_not_a_mark():
    assert label(_row(message="Fix\n\nConfidence: high\nScope-risk: narrow"), P)["label"] == "unknown"


def test_a_mark_wins_over_the_date():
    row = _row(when="2019-01-01", coauthors=["Claude <noreply@anthropic.com>"])
    assert label(row, P)["label"] == "declared_ai"


@pytest.mark.parametrize("row", [
    # a database cursor and a product named in prose are not marks
    _row(message="Close the cursor\n\nThe connection, cursor, bind parameters and execution"),
    _row(message="Docs\n\ngsf-mcp lets Cursor, Claude Desktop, or any MCP-capable agent ask"),
    # the committer is never read
    _row(committer=("Claude", "noreply@anthropic.com")),
    _row(committer=("github-actions[bot]", "41898282+github-actions[bot]@users.noreply.github.com")),
    # a branch name that only contains a prefix somewhere else
    _row(via_merge_subject="Merge pull request #3 from o/fix/codex/typo"),
])
def test_text_that_is_not_a_mark(row):
    assert label(row, P)["label"] == "unknown"


@pytest.mark.parametrize("name, entry", [
    ("dependabot[bot]", "dependabot"),
    ("renovate[bot]", "renovate"),
    ("pre-commit-ci[bot]", "pre-commit-ci"),
    ("github-actions[bot]", "github-actions"),
    ("sourcery-ai[bot]", "sourcery-ai"),
    ("some-release-tool[bot]", "[bot]"),
])
def test_bots(name, entry):
    assert label(_row(name=name, email=name + "@users.noreply.github.com"), P) == {
        "label": "bot", "source": "author", "entry": entry}


def test_a_rule_based_fixer_as_coauthor_is_a_bot():
    row = _row(coauthors=["sourcery-ai[bot] <58596630+sourcery-ai[bot]@users.noreply.github.com>"])
    assert label(row, P)["label"] == "bot"


@pytest.mark.parametrize("when, expected", [
    ("2020-03-01", "human_era"),
    ("2021-06-28", "human_era"),
    ("2021-06-29", "unknown"),  # the cutoff day itself is no longer human era
    ("2024-01-01", "unknown"),
])
def test_the_date(when, expected):
    assert label(_row(when=when), P) == {"label": expected, "source": "date" if expected == "human_era" else None,
                                         "entry": None}


def test_the_sensitivity_date_moves_the_cutoff():
    row = _row(when="2022-01-01")
    assert label(row, P)["label"] == "unknown"
    assert label(row, P, human_era_end=dt.date(2022, 11, 30))["label"] == "human_era"


def test_missing_fields_read_from_a_table_are_not_marks():
    # pandas reads a missing string as NaN, a float; a main-line commit has no merge subject.
    row = _row(via_merge_subject=float("nan"))
    row["message"] = float("nan")
    assert label(row, P)["label"] == "unknown"


def test_a_merge_takes_one_label_or_mixed():
    assert merge_label(["human_era", "human_era"]) == "human_era"
    assert merge_label(["declared_ai", "unknown"]) == "mixed"
    assert merge_label([]) is None


def test_changes_py_reads_either_table():
    assert changes_py({"changes_py": True}) is True
    assert changes_py({"py_files_added": 0, "py_files_modified": 1,
                       "py_files_deleted": 0, "py_files_renamed": 0}) is True
    assert changes_py({"py_files_added": 0, "py_files_modified": 0,
                       "py_files_deleted": 0, "py_files_renamed": 0}) is False
