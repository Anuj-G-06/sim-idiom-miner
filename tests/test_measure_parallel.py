import json

from sim_miner.scripts import measure_parallel as mp


def _row(name):
    return {"full_name": name, "repo_url": "https://github.com/" + name}


def test_each_repository_gets_its_own_directory():
    assert mp.slug("psf/black") == "psf__black"


def test_a_repository_with_a_repo_row_is_done_and_one_without_is_pending(tmp_path):
    done = tmp_path / "r" / "a__done"
    done.mkdir(parents=True)
    (done / "repos.jsonl").write_text(json.dumps({"full_name": "a/done"}) + "\n", encoding="utf-8")
    killed = tmp_path / "r" / "a__killed"
    killed.mkdir(parents=True)
    (killed / "repos.jsonl").write_text("", encoding="utf-8")

    left = mp.pending([_row("a/done"), _row("a/killed"), _row("a/new")], tmp_path)

    assert [r["full_name"] for r in left] == ["a/killed", "a/new"]


def test_prepare_writes_only_that_repositorys_row(tmp_path):
    d = mp.prepare(_row("a/b"), tmp_path)

    assert d == tmp_path / "r" / "a__b"
    rows = (d / "candidates.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(r)["full_name"] for r in rows] == ["a/b"]


def test_measure_writes_every_table_into_the_repositorys_directory(tmp_path):
    d = tmp_path / "r" / "a__b"
    argv = mp.command(d, tmp_path / "manifest.jsonl", tmp_path / "cache")

    def arg(flag):
        return argv[argv.index(flag) + 1]

    assert arg("--corpus") == str(d / "candidates.jsonl")
    assert arg("--manifest") == str(tmp_path / "manifest.jsonl")
    assert arg("--workdir") == str(tmp_path / "cache")
    for flag, table in (("--out", "files.jsonl"), ("--repos-out", "repos.jsonl"),
                        ("--commits-out", "repo_commits.jsonl"),
                        ("--removals-out", "file_removals.jsonl"),
                        ("--merged-out", "merged_commits.jsonl")):
        assert arg(flag) == str(d / table)
    assert "--resume" not in argv  # a rerun starts that repository clean


def test_a_run_that_exits_cleanly_without_a_repo_row_counts_as_failed(tmp_path, monkeypatch):
    # measure prints CLONE FAILED and carries on, so its exit code alone says nothing.
    import sys

    monkeypatch.setattr(mp, "command", lambda d, manifest, cache: [sys.executable, "-c", "pass"])

    name, rc, _ = mp._measure(_row("a/b"), tmp_path, tmp_path / "m.jsonl", tmp_path / "c")

    assert (name, rc) == ("a/b", mp.NO_REPO_ROW)
