"""When a repository first added an agent config file (criterion B6, docs/09).

A repository-level record, never a commit label. Paths are read from the
repository root, so a document about agents elsewhere in the tree does not count.
"""
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sim_miner.corpus import measure
from sim_miner.corpus.agent_config import config_entries, first_agent_config, pathspecs


def _repo(root):
    repo = root / "o__r"
    repo.mkdir()

    def commit(path, when, branch=None):
        env = dict(os.environ, GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when)
        run = lambda *a: subprocess.run(["git", "-C", str(repo), *a], check=True,
                                        capture_output=True, text=True, env=env)
        (repo / path).parent.mkdir(parents=True, exist_ok=True)
        (repo / path).write_text("x\n", encoding="utf-8")
        run("add", "-A")
        run("commit", "-q", "-m", "add " + path)

    subprocess.run(["git", "-C", str(repo), "init", "-q", "-b", "main"], check=True)
    for k, v in (("user.name", "t"), ("user.email", "t@t")):
        subprocess.run(["git", "-C", str(repo), "config", k, v], check=True)
    return repo, commit


def test_the_first_root_level_config_file_wins(tmp_path):
    repo, commit = _repo(tmp_path)
    commit("a.py", "2020-01-01T00:00:00+00:00")
    commit("docs/agent.md", "2021-01-01T00:00:00+00:00")       # not at the root
    commit("src/CLAUDE.md", "2022-01-01T00:00:00+00:00")       # not at the root
    commit(".cursor/rules/style.md", "2024-03-01T00:00:00+00:00")
    commit("CLAUDE.md", "2025-02-01T00:00:00+00:00")
    got = first_agent_config(repo, measure.git, config_entries())
    assert got["ai_config_first_added_path"] == ".cursor/rules/style.md"
    assert got["ai_config_first_added_date"] == "2024-03-01"
    assert len(got["ai_config_first_added_sha"]) == 40


def test_a_workflow_glob_matches_by_prefix(tmp_path):
    repo, commit = _repo(tmp_path)
    commit("a.py", "2020-01-01T00:00:00+00:00")
    commit(".github/workflows/claude-review.yml", "2025-06-01T00:00:00+00:00")
    got = first_agent_config(repo, measure.git, config_entries())
    assert got["ai_config_first_added_path"] == ".github/workflows/claude-review.yml"


def test_no_config_file_gives_empty_fields(tmp_path):
    repo, commit = _repo(tmp_path)
    commit("a.py", "2020-01-01T00:00:00+00:00")
    got = first_agent_config(repo, measure.git, config_entries())
    assert got == {"ai_config_first_added_sha": None, "ai_config_first_added_date": None,
                   "ai_config_first_added_path": None}


def test_pathspecs_are_root_anchored_globs():
    assert pathspecs(["CLAUDE.md", ".cursor/", ".github/workflows/claude*"]) == [
        ":(glob)CLAUDE.md", ":(glob).cursor/**", ":(glob).github/workflows/claude*",
    ]
