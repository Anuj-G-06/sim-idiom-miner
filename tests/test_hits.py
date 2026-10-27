"""Run 1's scan: every rule of every agent run over every (file, commit)."""
import collections
import json
import subprocess
import sys
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sim_miner.benchmark import hits
from sim_miner.benchmark.detect import count, detect, load_rules

RULE = {"id": "x-name", "language": "python",
        "metadata": {"idiom_id": "x", "pep": "1", "modern_from": "3.6"},
        "rule": {"kind": "identifier", "regex": "^x$"}}


def _rules_root(tmp_path, runs=("runA",), versions=("3.9", "3.15", "3.10")):
    root = tmp_path / "rules"
    for run in runs:
        for v in versions:
            d = root / run / v
            d.mkdir(parents=True)
            (d / "x-name.yml").write_text(json.dumps(RULE), encoding="utf-8")
    return root


def test_count_agrees_with_detect(tmp_path):
    rules = load_rules(_rules_root(tmp_path) / "runA" / "3.15")
    src = "x = 1\ny = x + x\n"
    assert count(src, rules) == dict(collections.Counter(m.rule_id for m in detect(src, rules)))
    assert count(src, rules) == {"x-name": 3}


def test_each_run_is_scanned_with_its_newest_version_folder(tmp_path):
    # As strings "3.9" sorts after "3.15"; as versions it is older.
    picked = hits.newest_folders(_rules_root(tmp_path))
    assert {run: p.name for run, p in picked.items()} == {"runA": "3.15"}


def _git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def _scan_two_versions(tmp_path):
    repo = tmp_path / "cache" / "o__r"
    repo.mkdir(parents=True)
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "t@t"); _git(repo, "config", "user.name", "t")
    shas = []
    for text in ("x = 1\n", "x = x + 1\ny = 2\n"):
        (repo / "a.py").write_text(text, encoding="utf-8")
        _git(repo, "add", "a.py"); _git(repo, "commit", "-q", "-m", "c")
        shas.append(subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                                   capture_output=True, text=True).stdout.strip())
    files = tmp_path / "files.jsonl"
    files.write_text("".join(json.dumps({"full_name": "o/r", "commit_sha": s,
                                         "file_path": "a.py"}) + "\n" for s in shas),
                     encoding="utf-8")
    out = tmp_path / "hits.jsonl"
    rc = hits.main(["--files", str(files), "--cache", str(tmp_path / "cache"),
                    "--rules-root", str(_rules_root(tmp_path, runs=("runA", "runB"))),
                    "--out", str(out), "--workers", "1"])
    assert rc == 0
    rows = [json.loads(l) for l in out.read_text(encoding="utf-8").splitlines()]
    return rows, (tmp_path / "hits.done").read_text(encoding="utf-8").split()


def test_a_repository_is_scanned_at_each_commit_and_counted_per_run(tmp_path):
    rows, done = _scan_two_versions(tmp_path)
    assert [r["hits"] for r in rows] == [
        {"runA": {"x-name": 1}, "runB": {"x-name": 1}},
        {"runA": {"x-name": 2}, "runB": {"x-name": 2}},
    ]
    assert done == ["o/r"]


def test_a_repository_split_over_several_jobs_is_done_once_all_are_written(tmp_path, monkeypatch):
    # One job per repository left zulip/zulip's versions on a single worker
    # for hours while the rest sat idle.
    monkeypatch.setattr(hits, "CHUNK", 1)
    rows, done = _scan_two_versions(tmp_path)
    assert [r["hits"]["runA"] for r in rows] == [{"x-name": 1}, {"x-name": 2}]
    assert done == ["o/r"]


def test_a_long_history_is_split_into_jobs_of_at_most_chunk_versions(tmp_path, monkeypatch):
    files = tmp_path / "files.jsonl"
    files.write_text("".join(json.dumps({"full_name": n, "commit_sha": s, "file_path": "a.py"}) + "\n"
                             for n, s in [("o/r", "1"), ("o/r", "2"), ("o/r", "3"), ("p/q", "4")]),
                     encoding="utf-8")
    monkeypatch.setattr(hits, "CHUNK", 2)
    jobs = list(hits._jobs(files, "cache", set()))
    # (repository, how many jobs it has, versions in this job)
    assert [(j[0], j[1], len(j[2])) for j in jobs] == [("o/r", 2, 2), ("o/r", 2, 1), ("p/q", 1, 1)]
