"""The commits that reach the main line through a merge (criterion B6, docs/09).

The file and commit tables walk the main line, each merge carrying the whole
diff of its branch, so a branch's own commits were never recorded. These tests
pin which merge brought each one in, and what its row records.
"""
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sim_miner.corpus import measure
from sim_miner.corpus.merged_commits import MERGED_COLUMNS, all_commits, brought_in, collect


def test_each_branch_commit_maps_to_the_main_line_merge_that_brought_it_in():
    # main line: a - b - M1 - c - M2 - O
    #   M1 merges f1 - f2 (branched from a)
    #   M2 merges g1 - g2, where g2 merged M1 into the branch: M1's side is
    #      already on main, so only g1 and g2 are new
    #   O is an octopus merging h1 (from M2) and k1 (from c)
    parents = {
        "a": [], "b": ["a"], "M1": ["b", "f2"], "f1": ["a"], "f2": ["f1"],
        "c": ["M1"], "g1": ["a"], "g2": ["g1", "M1"], "M2": ["c", "g2"],
        "h1": ["M2"], "k1": ["c"], "O": ["M2", "h1", "k1"],
    }
    main_line = ["a", "b", "M1", "c", "M2", "O"]
    assert brought_in(main_line, parents) == {
        "f1": "M1", "f2": "M1", "g1": "M2", "g2": "M2", "h1": "O", "k1": "O",
    }


def _repo(root):
    repo = root / "o__r"
    repo.mkdir()

    def git(*args, when="2024-01-01T12:00:00+00:00", name="t", email="t@t"):
        env = dict(os.environ, GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when,
                   GIT_AUTHOR_NAME=name, GIT_AUTHOR_EMAIL=email,
                   GIT_COMMITTER_NAME="GitHub", GIT_COMMITTER_EMAIL="noreply@github.com")
        return subprocess.run(["git", "-C", str(repo), *args], check=True,
                              capture_output=True, text=True, env=env).stdout.strip()

    def write(path, text):
        (repo / path).parent.mkdir(parents=True, exist_ok=True)
        (repo / path).write_text(text, encoding="utf-8")

    git("init", "-q", "-b", "main")
    write("a.py", "x = 1\n")
    git("add", "-A")
    git("commit", "-q", "-m", "c1", when="2020-01-01T12:00:00+00:00")
    git("checkout", "-q", "-b", "feat")
    write("pkg/x.py", "y = 2\n")
    git("add", "-A")
    git("commit", "-q", "-m",
        "Add x\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
        when="2021-05-01T12:00:00+00:00", name="Ada", email="ada@example.com")
    write("notes.txt", "n\n")
    git("add", "-A")
    git("commit", "-q", "-m", "Add notes", when="2021-05-02T12:00:00+00:00")
    git("checkout", "-q", "main")
    write("a.py", "x = 3\n")
    git("commit", "-q", "-am", "c2", when="2021-07-01T12:00:00+00:00")
    git("merge", "-q", "--no-ff", "-m", "Merge pull request #1 from o/codex/add-x", "feat",
        when="2021-08-01T12:00:00+00:00")
    return repo, git


def test_rows_record_each_branch_commit_raw_with_its_merge(tmp_path):
    repo, git = _repo(tmp_path)
    merge = git("rev-parse", "HEAD")
    rows = {r["subject"]: r for r in collect(repo, "o/r", measure.git)}

    assert sorted(rows) == ["Add notes", "Add x"]  # c1, c2 and the merge are main line
    x = rows["Add x"]
    assert set(x) == set(MERGED_COLUMNS)
    assert x["full_name"] == "o/r"
    assert x["via_merge"] == merge
    assert x["via_merge_subject"] == "Merge pull request #1 from o/codex/add-x"
    assert x["author_name"] == "Ada"
    assert x["author_date"] == "2021-05-01"  # its own date, not the merge's
    assert x["committer_name"] == "GitHub"
    assert x["coauthors"] == ["Claude Opus 5.5 <noreply@anthropic.com>"]
    assert x["py_paths"] == ["pkg/x.py"]
    assert x["changes_py"] is True
    assert rows["Add notes"]["changes_py"] is False


def test_measure_writes_them_beside_the_commit_table(tmp_path, monkeypatch):
    import json
    repo, git = _repo(tmp_path)
    head = git("rev-parse", "HEAD")
    (tmp_path / "candidates.jsonl").write_text('{"full_name": "o/r"}\n', encoding="utf-8")
    monkeypatch.setattr(measure, "clone", lambda name, dest, pin=None: head)
    out = tmp_path / "out"
    out.mkdir()
    assert measure.main([
        "--corpus", str(tmp_path / "candidates.jsonl"), "--manifest", str(tmp_path / "m.jsonl"),
        "--out", str(out / "files.jsonl"), "--repos-out", str(out / "repos.jsonl"),
        "--commits-out", str(out / "repo_commits.jsonl"),
        "--removals-out", str(out / "file_removals.jsonl"), "--workdir", str(tmp_path),
    ]) == 0
    merged = [json.loads(l) for l in (out / "merged_commits.jsonl").read_text(encoding="utf-8").splitlines()]
    assert sorted(r["subject"] for r in merged) == ["Add notes", "Add x"]
    assert {r["via_merge"] for r in merged} == {head}
    repo_row = json.loads((out / "repos.jsonl").read_text(encoding="utf-8"))
    assert repo_row["merged_commits"] == 2
    assert repo_row["ai_config_first_added_path"] is None


def test_all_commits_adds_the_main_lines_own_commits(tmp_path):
    # Every non-merge commit reachable from HEAD is on the main line or came
    # in through a merge, so this is the whole population a label applies to.
    repo, git = _repo(tmp_path)
    rows = {r["subject"]: r for r in all_commits(repo, "o/r", measure.git)}
    assert sorted(rows) == ["Add notes", "Add x", "c1", "c2"]
    assert rows["c1"]["via_merge"] is None and rows["c1"]["via_merge_subject"] is None
    assert rows["c1"]["py_paths"] == ["a.py"]
    assert rows["Add x"]["via_merge"] == git("rev-parse", "HEAD")


def test_a_history_without_merges_has_no_merged_commits(tmp_path):
    repo, git = _repo(tmp_path)
    git("reset", "-q", "--hard", "HEAD^1")  # back to c2: no merge on the main line
    assert collect(repo, "o/r", measure.git) == []


def test_control_characters_in_a_message_do_not_split_the_record(tmp_path):
    # Found on run 2: sipyourdrink-ltd/bernstein has a message holding \x02 and \x03, the single
    # bytes the parser used to split records on.
    repo, git = _repo(tmp_path)
    (repo / "b.py").write_text("z = 1\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-q", "-m", "Odd \x02 bytes \x03 here\n\nbody", when="2025-01-01T00:00:00+00:00")
    rows = {r["subject"]: r for r in all_commits(repo, "o/r", measure.git)}
    assert "Odd \x02 bytes \x03 here" in rows
    assert rows["Odd \x02 bytes \x03 here"]["py_paths"] == ["b.py"]
    assert len(rows) == 5
