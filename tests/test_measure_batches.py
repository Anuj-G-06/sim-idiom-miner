"""Measure reads a repository's file versions a batch at a time.

One `read_many` call for every version of every file held all of them in
memory at once: 2.2 GB for a single repository in run 1, with zulip/zulip's
72,110 first-parent commits still to come. The rows must not depend on the
batch size.
"""
import subprocess
import sys
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sim_miner.corpus import measure


def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args],
                          check=True, capture_output=True, text=True).stdout


def _repo(tmp_path):
    repo = tmp_path / "cache" / "o__r"
    repo.mkdir(parents=True)
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "t@t")
    _git(repo, "config", "user.name", "t")
    for i, (path, text) in enumerate([("a.py", "x = 1\n"), ("b.py", "y = 2\n"),
                                      ("a.py", "x = 3\n"), ("c.py", "z = 4\n"),
                                      ("b.py", "y = 5\n")]):
        (repo / path).write_text(text, encoding="utf-8")
        _git(repo, "add", path)
        _git(repo, "commit", "-q", "-m", "c%d" % i)
    (tmp_path / "candidates.jsonl").write_text('{"full_name": "o/r"}\n', encoding="utf-8")
    return _git(repo, "rev-parse", "HEAD").strip()


def _measure(tmp_path, monkeypatch, batch):
    head = _git(tmp_path / "cache" / "o__r", "rev-parse", "HEAD").strip()
    monkeypatch.setattr(measure, "clone", lambda name, dest, pin=None: head)
    monkeypatch.setattr(measure, "READ_BATCH", batch)
    reads = []
    real = measure.read_many
    monkeypatch.setattr(measure, "read_many",
                        lambda repo, pairs: reads.append(len(pairs)) or real(repo, pairs))
    out = tmp_path / ("batch%d" % batch)
    out.mkdir()
    assert measure.main([
        "--corpus", str(tmp_path / "candidates.jsonl"),
        "--manifest", str(tmp_path / "manifest.jsonl"),
        "--out", str(out / "files.jsonl"),
        "--repos-out", str(out / "repos.jsonl"),
        "--commits-out", str(out / "repo_commits.jsonl"),
        "--removals-out", str(out / "file_removals.jsonl"),
        "--workdir", str(tmp_path / "cache"),
    ]) == 0
    return (out / "files.jsonl").read_text(encoding="utf-8"), reads


def test_versions_are_read_in_batches_of_whole_paths(tmp_path, monkeypatch):
    _repo(tmp_path)
    _rows, reads = _measure(tmp_path, monkeypatch, 1)
    assert reads == [2, 2, 1]  # a.py, b.py, c.py: a path is never split


def test_the_rows_do_not_depend_on_the_batch_size(tmp_path, monkeypatch):
    _repo(tmp_path)
    whole, reads = _measure(tmp_path, monkeypatch, 10**6)
    assert reads == [5]
    batched, _ = _measure(tmp_path, monkeypatch, 1)
    assert len(whole.splitlines()) == 5
    assert batched == whole
