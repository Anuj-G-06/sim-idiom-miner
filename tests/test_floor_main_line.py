"""A floor is what each first-parent commit's own files declare (#34, criterion B4).

Run 1 built the floor from every branch reachable from the pin, dated each
change by author date, and never expired a source that was deleted or stopped
declaring. Against what each first-parent commit's own files declare, 23% of
run 1's first-parent commits carried a different floor. The repository below
holds all three causes:

    c1  2020-01-01  pyproject requires-python >=3.6; .travis.yml tests 2.7 and 3.6
    b1  2020-02-01  on a branch: requires-python >=3.8
    c2  2020-03-01  an unrelated change; its own files still say >=3.6
    m   2020-04-01  the merge that lands b1; from here the files say >=3.8
    c3  authored 2019-12-01, committed 2020-05-01: an old commit landing late
    c4  2020-06-01  drops requires-python, deletes .travis.yml, adds a workflow
                    testing 3.10 to 3.12, which is now the only floor declared
"""
import json
import os
import subprocess
import sys
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sim_miner.corpus import measure
from sim_miner.corpus.floor import build_timeline, floor_at

PYPROJECT = '[project]\nname = "t"\nrequires-python = "{}"\n'
WORKFLOW = 'jobs:\n  t:\n    strategy:\n      matrix:\n        python-version: ["3.10", "3.11", "3.12"]\n'
EXPECTED = {"c1": (3, 6), "c2": (3, 6), "m": (3, 8), "c3": (3, 8), "c4": (3, 10)}


def _repo(root):
    repo = root / "cache" / "o__r"
    repo.mkdir(parents=True)

    def git(*args, author=None, committer=None):
        env = dict(os.environ)
        if author:
            env["GIT_AUTHOR_DATE"] = author
            env["GIT_COMMITTER_DATE"] = committer or author
        return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True,
                              text=True, env=env).stdout.strip()

    def write(path, text):
        (repo / path).parent.mkdir(parents=True, exist_ok=True)
        (repo / path).write_text(text, encoding="utf-8")

    git("init", "-q", "-b", "main")
    git("config", "user.email", "t@t")
    git("config", "user.name", "t")
    write("pyproject.toml", PYPROJECT.format(">=3.6"))
    write(".travis.yml", 'language: python\npython:\n  - "2.7"\n  - "3.6"\n')
    write("a.py", "x = 1\n")
    git("add", "-A")
    git("commit", "-q", "-m", "c1", author="2020-01-01T12:00:00+00:00")
    shas = {"c1": git("rev-parse", "HEAD")}
    git("checkout", "-q", "-b", "side")
    write("pyproject.toml", PYPROJECT.format(">=3.8"))
    git("commit", "-qam", "b1", author="2020-02-01T12:00:00+00:00")
    shas["b1"] = git("rev-parse", "HEAD")
    git("checkout", "-q", "main")
    write("a.py", "x = 2\n")
    git("commit", "-qam", "c2", author="2020-03-01T12:00:00+00:00")
    shas["c2"] = git("rev-parse", "HEAD")
    git("merge", "-q", "--no-ff", "side", "-m", "m", author="2020-04-01T12:00:00+00:00")
    shas["m"] = git("rev-parse", "HEAD")
    write("a.py", "x = 3\n")
    git("commit", "-qam", "c3", author="2019-12-01T12:00:00+00:00", committer="2020-05-01T12:00:00+00:00")
    shas["c3"] = git("rev-parse", "HEAD")
    write("pyproject.toml", '[project]\nname = "t"\n')
    (repo / ".travis.yml").unlink()
    write(".github/workflows/ci.yml", WORKFLOW)
    write("a.py", "x = 4\n")
    git("add", "-A")
    git("commit", "-q", "-m", "c4", author="2020-06-01T12:00:00+00:00")
    shas["c4"] = git("rev-parse", "HEAD")
    return repo, shas


def test_each_first_parent_commit_takes_the_floor_its_own_files_declare(tmp_path):
    repo, shas = _repo(tmp_path)
    landing = measure.main_line_times(repo)
    assert shas["b1"] not in landing  # a branch commit is not on the main line
    timeline = build_timeline(measure.floor_history(repo))
    got = {name: floor_at(timeline, landing[shas[name]]) for name in EXPECTED}
    assert got == EXPECTED


def test_landing_times_follow_first_parent_order_even_when_dates_run_backwards(tmp_path):
    repo, shas = _repo(tmp_path)
    landing = measure.main_line_times(repo)
    order = [landing[shas[n]] for n in ("c1", "c2", "m", "c3", "c4")]
    assert order == sorted(order) and len(set(order)) == len(order)


def test_measure_writes_those_floors_into_commit_and_file_rows(tmp_path, monkeypatch):
    repo, shas = _repo(tmp_path)
    head = shas["c4"]
    (tmp_path / "candidates.jsonl").write_text('{"full_name": "o/r"}\n', encoding="utf-8")
    monkeypatch.setattr(measure, "clone", lambda name, dest, pin=None: head)
    out = tmp_path / "out"
    out.mkdir()
    assert measure.main([
        "--corpus", str(tmp_path / "candidates.jsonl"), "--manifest", str(tmp_path / "manifest.jsonl"),
        "--out", str(out / "files.jsonl"), "--repos-out", str(out / "repos.jsonl"),
        "--commits-out", str(out / "repo_commits.jsonl"), "--removals-out", str(out / "file_removals.jsonl"),
        "--workdir", str(tmp_path / "cache"),
    ]) == 0
    name_of = {v: k for k, v in shas.items()}
    commits = {name_of[r["commit_sha"]]: r["python_floor"]
               for r in map(json.loads, (out / "repo_commits.jsonl").read_text(encoding="utf-8").splitlines())}
    assert commits == {k: "%d.%d" % v for k, v in EXPECTED.items()}
    files = {name_of[r["commit_sha"]]: r["python_floor_at_commit"]
             for r in map(json.loads, (out / "files.jsonl").read_text(encoding="utf-8").splitlines())}
    assert files == {k: "%d.%d" % EXPECTED[k] for k in ("c1", "c2", "c3", "c4")}


def test_the_stored_floor_check_reads_each_sampled_commit_afresh(tmp_path):
    # The acceptance check for #34, run by every profile: a sampled commit's
    # stored floor must equal what its own files declare, read independently
    # of the walk that produced it.
    from sim_miner.profile.run import verify
    repo, shas = _repo(tmp_path)
    rows = [{"commit_sha": shas[n], "alive_files": 1, "python_floor_key": 3000 + EXPECTED[n][1]}
            for n in EXPECTED]
    v = verify(repo, rows, 10, "seed")
    assert (v["floor_checked"], v["floor_wrong"]) == (5, 0)
    rows[1]["python_floor_key"] = 3008  # c2 stored as 3.8, as run 1 had it
    v = verify(repo, rows, 10, "seed")
    assert v["floor_wrong"] == 1 and v["floor_examples"][0][:2] == [shas["c2"], 3008]
