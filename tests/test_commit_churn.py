"""Lines and files each commit changed, for the authorship model's inputs (docs/09, tier 3)."""
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sim_miner.corpus import measure
from sim_miner.corpus.commit_churn import churn


def test_churn_counts_lines_and_files_per_commit(tmp_path):
    repo = tmp_path / "r"
    repo.mkdir()

    def git(*a):
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
                   GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        return subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True,
                              text=True, env=env).stdout.strip()

    git("init", "-q", "-b", "main")
    (repo / "a.py").write_text("x = 1\ny = 2\n", encoding="utf-8")
    (repo / "README.md").write_text("hi\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-q", "-m", "first")
    first = git("rev-parse", "HEAD")
    (repo / "a.py").write_text("x = 1\n", encoding="utf-8")
    (repo / "tests").mkdir()
    (repo / "tests" / "test_a.py").write_text("def test():\n    pass\n", encoding="utf-8")
    (repo / "logo.png").write_bytes(b"\x89PNG\x00\x01")
    git("add", "-A")
    git("commit", "-q", "-m", "second")
    second = git("rev-parse", "HEAD")

    got = churn(repo, measure.git)
    assert got[first] == {
        "files_changed": 2, "files_added": 2, "files_deleted": 0, "lines_added": 3, "lines_deleted": 0,
        "py_files_changed": 1, "py_lines_added": 2, "py_lines_deleted": 0, "test_files_changed": 0,
        "binary_files_changed": 0,
    }
    assert got[second] == {
        "files_changed": 3, "files_added": 2, "files_deleted": 0, "lines_added": 2, "lines_deleted": 1,
        "py_files_changed": 2, "py_lines_added": 2, "py_lines_deleted": 1, "test_files_changed": 1,
        "binary_files_changed": 1,
    }
