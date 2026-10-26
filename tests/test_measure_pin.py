"""Measure the commit the manifest pinned, not whatever HEAD a clone holds.

`clone()` reused any clone already on disk and measured its HEAD. A reused
clone is as old as the run that made it and a fresh one as new as today, so
one corpus mixed snapshots from different weeks, and none of them was the
SHA that data/external/corpus-manifest.jsonl pins for others to re-fetch.
"""
import json
import sys
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sim_miner.corpus import measure

PIN = "p" * 40


def _fake_git(calls, present):
    def git(cwd, *args, timeout=1800):
        calls.append(args[0])
        if args[0] == "cat-file" and not present:
            raise RuntimeError("fatal: Not a valid object name")
        return PIN + "\n" if args[0] == "rev-parse" else ""
    return git


def test_a_reused_clone_without_the_pin_fetches_it_then_moves_head(tmp_path, monkeypatch):
    dest = tmp_path / "a__one"
    (dest / ".git").mkdir(parents=True)
    calls = []
    monkeypatch.setattr(measure, "git", _fake_git(calls, present=False))
    assert measure.clone("a/one", dest, pin=PIN) == PIN
    assert calls == ["cat-file", "fetch", "update-ref", "rev-parse"]


def test_a_clone_that_has_the_pin_is_moved_without_a_fetch(tmp_path, monkeypatch):
    dest = tmp_path / "a__one"
    (dest / ".git").mkdir(parents=True)
    calls = []
    monkeypatch.setattr(measure, "git", _fake_git(calls, present=True))
    measure.clone("a/one", dest, pin=PIN)
    assert calls == ["cat-file", "update-ref", "rev-parse"]


def test_measure_asks_clone_for_each_candidates_pinned_commit(tmp_path, monkeypatch):
    (tmp_path / "candidates.jsonl").write_text(
        json.dumps({"full_name": "a/one", "commit_sha": PIN}) + "\n", encoding="utf-8")
    seen = []

    def fake_clone(name, dest, pin=None):
        seen.append(pin)
        raise RuntimeError("stop before any git runs")

    monkeypatch.setattr(measure, "clone", fake_clone)
    measure.main(["--corpus", str(tmp_path / "candidates.jsonl"),
                  "--out", str(tmp_path / "files.jsonl"),
                  "--repos-out", str(tmp_path / "repos.jsonl"),
                  "--commits-out", str(tmp_path / "repo_commits.jsonl"),
                  "--removals-out", str(tmp_path / "file_removals.jsonl"),
                  "--workdir", str(tmp_path / "cache")])
    assert seen == [PIN]


def test_the_pin_comes_from_the_manifest_when_the_candidate_has_none(tmp_path, monkeypatch):
    # frame.py writes "commit_sha": None and `sim manifest` pins every repo in
    # corpus-manifest.jsonl without writing back, so on 26 Oct 2026 all 188
    # candidates were unpinned and every repo had been measured at a HEAD.
    (tmp_path / "candidates.jsonl").write_text(
        json.dumps({"full_name": "a/one", "commit_sha": None}) + "\n", encoding="utf-8")
    (tmp_path / "manifest.jsonl").write_text(
        json.dumps({"full_name": "a/one", "commit_sha": PIN}) + "\n", encoding="utf-8")
    seen = []

    def fake_clone(name, dest, pin=None):
        seen.append(pin)
        raise RuntimeError("stop before any git runs")

    monkeypatch.setattr(measure, "clone", fake_clone)
    measure.main(["--corpus", str(tmp_path / "candidates.jsonl"),
                  "--manifest", str(tmp_path / "manifest.jsonl"),
                  "--out", str(tmp_path / "files.jsonl"),
                  "--repos-out", str(tmp_path / "repos.jsonl"),
                  "--commits-out", str(tmp_path / "repo_commits.jsonl"),
                  "--removals-out", str(tmp_path / "file_removals.jsonl"),
                  "--workdir", str(tmp_path / "cache")])
    assert seen == [PIN]
