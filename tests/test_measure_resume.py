"""Measuring must not destroy the measurement it is replacing.

`measure.main` opened all three outputs in "w" mode, so the file was
truncated the moment the run started and a crash at repo 180 of 188 left
nothing behind. That is not hypothetical: a one-repo smoke run on 6 October
overwrote a full measurement, and issue #13's "67 of 142 unmeasured" was
stale from that moment because the real figure became 141 of 142.

A run over 188 repositories clones gigabytes and takes hours, so the chance
of an interruption is high and the cost of losing the whole thing is the
entire run.
"""
import json
import sys
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sim_miner.corpus import measure
from sim_miner.corpus.measure import already_measured, purge_incomplete


def _write(p, names):
    p.write_text("\n".join(json.dumps({"full_name": n}) for n in names) + "\n",
                 encoding="utf-8")


def _names(p):
    return [json.loads(l)["full_name"]
            for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def _run(tmp_path, *extra):
    return measure.main([
        "--corpus", str(tmp_path / "candidates.jsonl"),
        "--manifest", str(tmp_path / "manifest.jsonl"),
        "--out", str(tmp_path / "files.jsonl"),
        "--repos-out", str(tmp_path / "repos.jsonl"),
        "--commits-out", str(tmp_path / "repo_commits.jsonl"),
        "--removals-out", str(tmp_path / "file_removals.jsonl"),
        "--workdir", str(tmp_path / "cache"),
        *extra,
    ])


def _broken(monkeypatch):
    # No network and no git: the clone "succeeds" and the first real step fails.
    monkeypatch.setattr(measure, "clone", lambda name, dest, pin=None: "f" * 40)

    def boom(_repo):
        raise RuntimeError("git log exploded")

    monkeypatch.setattr(measure, "floor_history", boom)


def test_a_missing_file_means_nothing_is_done_yet(tmp_path):
    assert already_measured(tmp_path / "nope.jsonl") == set()


def test_repositories_already_in_the_output_are_reported_as_done(tmp_path):
    p = tmp_path / "repos.jsonl"
    _write(p, ["a/one", "b/two"])
    assert already_measured(p) == {"a/one", "b/two"}


def test_a_truncated_last_line_does_not_abort_the_resume(tmp_path):
    # A run killed mid-write leaves a partial JSON line. Refusing to parse it
    # would make the crash that resume exists for also break resume.
    p = tmp_path / "repos.jsonl"
    p.write_text('{"full_name": "a/one"}\n{"full_name": "b/tw',
                 encoding="utf-8")
    assert already_measured(p) == {"a/one"}


def test_an_empty_file_is_not_an_error(tmp_path):
    p = tmp_path / "repos.jsonl"
    p.write_text("", encoding="utf-8")
    assert already_measured(p) == set()


def test_resume_drops_the_rows_of_a_repo_whose_repo_row_never_landed(tmp_path):
    # The real failure, 22 Oct 2026: files.jsonl and repo_commits.jsonl held
    # rows for 21 repos and repos.jsonl for 17, because the last repo rows
    # were still in a write buffer when the run was killed. Appending after
    # them would leave those four repos recorded twice, once half-written.
    files = tmp_path / "files.jsonl"
    _write(files, ["a/one", "a/one", "b/two"])
    assert purge_incomplete([files], {"a/one"}) == {"files.jsonl": 1}
    assert _names(files) == ["a/one", "a/one"]


def test_purge_drops_a_truncated_line_so_the_next_append_starts_clean(tmp_path):
    # Left in place, the next append would be glued onto the partial row and
    # both would be lost to the parser.
    p = tmp_path / "repos.jsonl"
    p.write_text('{"full_name": "a/one"}\n{"full_name": "b/tw', encoding="utf-8")
    purge_incomplete([p], {"a/one"})
    assert p.read_text(encoding="utf-8") == '{"full_name": "a/one"}\n'


def test_one_failing_repository_does_not_end_the_run(tmp_path, monkeypatch):
    _write(tmp_path / "candidates.jsonl", ["a/broken"])
    _broken(monkeypatch)
    assert _run(tmp_path) == 0
    assert _names(tmp_path / "repos.jsonl") == []      # nothing half-written
    assert _names(tmp_path / "files.jsonl") == []
    manifest = json.loads((tmp_path / "files.manifest.json").read_text(encoding="utf-8"))
    assert manifest["repos_done"][0]["error"].startswith("RuntimeError")


def test_resume_keeps_what_the_manifest_knew_about_earlier_repos(tmp_path, monkeypatch):
    # The manifest used to be rewritten with only the resumed repos, so it
    # forgot how every earlier repo had been read.
    _write(tmp_path / "candidates.jsonl", ["a/one", "b/broken"])
    _write(tmp_path / "repos.jsonl", ["a/one"])
    (tmp_path / "files.manifest.json").write_text(json.dumps(
        {"repos_done": [{"full_name": "a/one", "file_rows": 5}]}), encoding="utf-8")
    _broken(monkeypatch)
    assert _run(tmp_path, "--resume") == 0
    manifest = json.loads((tmp_path / "files.manifest.json").read_text(encoding="utf-8"))
    assert [m["full_name"] for m in manifest["repos_done"]] == ["a/one", "b/broken"]
    assert manifest["file_rows"] == 5


def test_blobs_are_backfilled_before_any_history_walk_reads_them(tmp_path, monkeypatch):
    # On a blobless clone, `log --numstat -M` and `show <sha>:<manifest>` fetch
    # each missing blob as its own round trip. Walked before the backfill,
    # sabnzbd/sabnzbd's 8,988 first-parent commits passed git's 30-minute
    # timeout; walked after it, the same reads are local.
    _write(tmp_path / "candidates.jsonl", ["a/repo"])
    calls = []
    monkeypatch.setattr(measure, "clone", lambda name, dest, pin=None: "f" * 40)
    monkeypatch.setattr(measure, "backfill", lambda repo, git: calls.append("backfill"))
    monkeypatch.setattr(measure, "floor_history", lambda repo: calls.append("floors") or [])

    def chain(_repo):
        calls.append("chain")
        raise RuntimeError("stop here")

    monkeypatch.setattr(measure, "commit_chain", chain)
    assert _run(tmp_path) == 0
    assert calls == ["backfill", "floors", "chain"]
