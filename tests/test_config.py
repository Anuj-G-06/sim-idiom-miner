"""Configuration from .env, so a run does not depend on an interactive login.

Authentication used to come from `gh auth login`, which is fine at a
laptop and useless anywhere else: CI has no browser, and a peer who does
not use the GitHub CLI could not run the pipeline at all.

Resolution order, and the reasons for it:

    1. the real environment    CI injects secrets this way, and an explicit
                               export must beat a stale file on disk
    2. .env                    local development, gitignored, per-checkout
    3. `gh auth token`         convenience, so an already-signed-in laptop
                               needs no setup at all

Unauthenticated is not a fallback. Search is ~10 requests/minute and core
60/hour against 5,000 authenticated, so an anonymous run does not fail
cleanly -- it crawls, then starts returning 403s partway through, which
looks like a bug in the pipeline rather than a missing token.
"""

import sys, pathlib, textwrap

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pytest

from sim_miner.config import github_token, load_env, parse_env


# ----------------------------------------------------------------- parsing
def test_a_plain_assignment_is_read():
    assert parse_env("GITHUB_TOKEN=ghp_abc123\n") == {"GITHUB_TOKEN": "ghp_abc123"}


def test_quotes_are_stripped():
    assert parse_env("A=\"x\"\nB='y'\n") == {"A": "x", "B": "y"}


def test_comments_and_blank_lines_are_ignored():
    env = parse_env("# a comment\n\nA=1\n   # indented\nB=2\n")
    assert env == {"A": "1", "B": "2"}


def test_an_export_prefix_is_tolerated():
    # People paste these straight out of a shell profile.
    assert parse_env("export GITHUB_TOKEN=abc\n") == {"GITHUB_TOKEN": "abc"}


def test_whitespace_around_the_equals_is_tolerated():
    assert parse_env("A = 1\n") == {"A": "1"}


def test_a_value_containing_an_equals_keeps_it():
    assert parse_env("URL=https://x/y?a=b\n") == {"URL": "https://x/y?a=b"}


def test_a_line_with_no_equals_is_skipped_not_fatal():
    assert parse_env("nonsense\nA=1\n") == {"A": "1"}


def test_an_empty_value_is_treated_as_absent():
    # `GITHUB_TOKEN=` in a half-filled .env must not read as a valid token,
    # or the run fails later with a 401 instead of a clear message here.
    assert parse_env("GITHUB_TOKEN=\n") == {}


# -------------------------------------------------------------- precedence
def test_the_real_environment_beats_the_dotenv_file(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("GITHUB_TOKEN=from_file\n", encoding="utf-8")
    monkeypatch.setenv("GITHUB_TOKEN", "from_environment")
    assert github_token(tmp_path, allow_gh=False) == "from_environment"


def test_the_dotenv_file_is_used_when_the_environment_is_empty(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("GITHUB_TOKEN=from_file\n", encoding="utf-8")
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)
    assert github_token(tmp_path, allow_gh=False) == "from_file"


def test_gh_token_is_also_accepted(tmp_path, monkeypatch):
    # The GitHub CLI's own variable. Accepting both means one fewer thing
    # to get wrong.
    (tmp_path / ".env").write_text("GH_TOKEN=from_gh_var\n", encoding="utf-8")
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)
    assert github_token(tmp_path, allow_gh=False) == "from_gh_var"


def test_a_missing_dotenv_is_not_an_error(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)
    assert github_token(tmp_path, allow_gh=False) is None


def test_load_env_does_not_overwrite_what_is_already_set(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("A=from_file\n", encoding="utf-8")
    monkeypatch.setenv("A", "already_set")
    load_env(tmp_path)
    import os

    assert os.environ["A"] == "already_set"


def test_load_env_sets_what_is_missing(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("SIM_TEST_ONLY=xyz\n", encoding="utf-8")
    monkeypatch.delenv("SIM_TEST_ONLY", raising=False)
    load_env(tmp_path)
    import os

    assert os.environ["SIM_TEST_ONLY"] == "xyz"


# ------------------------------------------------------------- the example
def test_a_dotenv_example_is_committed_and_the_real_one_is_not():
    # The example documents what to fill in; .env itself holds a credential
    # and must never be committed.
    assert (ROOT / ".env.example").exists()
    ignored = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "\n.env\n" in ignored or ignored.startswith(".env\n"), ignored


def test_the_example_names_the_variable_the_code_reads():
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert "GITHUB_TOKEN" in text
