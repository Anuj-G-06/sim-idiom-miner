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
    jobs = list(hits._jobs(files, "cache", set(), "sgconfig.yml"))
    # (repository, how many jobs it has, versions in this job)
    assert [(j[0], j[1], len(j[2])) for j in jobs] == [("o/r", 2, 2), ("o/r", 2, 1), ("p/q", 1, 1)]


def _three_rules(tmp_path):
    """x-name, plus a pattern rule and one with constraints, in two runs."""
    root = _rules_root(tmp_path, runs=("runA", "runB"), versions=("3.15",))
    extra = {
        "print-call": {"rule": {"pattern": "print($A)"}},
        "len-call": {"rule": {"pattern": "$F($$$ARGS)"},
                     "constraints": {"F": {"regex": "^len$"}}},
    }
    for run in ("runA", "runB"):
        for rid, body in extra.items():
            doc = {"id": rid, "language": "python",
                   "metadata": {"idiom_id": rid, "pep": "1", "modern_from": "3.6"}, **body}
            (root / run / "3.15" / (rid + ".yml")).write_text(json.dumps(doc), encoding="utf-8")
    return root


def test_the_cli_scan_counts_what_count_does(tmp_path):
    # The CLI runs every rule in one pass per file; count() walks the tree
    # once per rule. They must agree to the rule, or run 1's counts would
    # depend on the engine.
    root = _three_rules(tmp_path)
    src = tmp_path / "src"
    src.mkdir()
    texts = {"0.py": "x = 1\nprint(x)\n", "1.py": "print(len(x), len([x]))\n",
             "2.py": "", "3.py": "def f(x):\n    return len(x) + x\n"}
    for name, text in texts.items():
        (src / name).write_text(text, encoding="utf-8")
    config = hits.write_cli_rules(root, None, tmp_path / "sg")
    got = hits.cli_counts(config, src)
    rules = hits.load_runs(root)
    assert {name: dict(got.get(name, {})) for name in texts} == \
        {name: count(text, rules) for name, text in texts.items()}
    assert got["1.py"]["runB/len-call"] == 2


def test_a_rule_id_repeated_within_a_run_is_refused(tmp_path):
    # count() keeps the last rule of a repeated id; the CLI would add both.
    root = _rules_root(tmp_path, versions=("3.15",))
    (root / "runA" / "3.15" / "copy.yml").write_text(json.dumps(RULE), encoding="utf-8")
    try:
        hits.write_cli_rules(root, None, tmp_path / "sg")
    except ValueError as e:
        assert "x-name" in str(e)
    else:
        raise AssertionError("a repeated rule id was accepted")
