"""line_changes counts lines added and deleted in a window, from files.jsonl and from the churn counts."""

import json

from sim_miner.scripts.line_changes import main, utc, years


def file_row(name, sha, date, added, deleted, **flags):
    return {"full_name": name, "commit_sha": sha, "file_path": "a.py", "author_date": date,
            "lines_added": added, "lines_deleted": deleted, "is_test": False, "is_vendored": False,
            "is_generated": False, **flags}


def write_jsonl(path, rows):
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def test_the_window_is_cut_into_12_month_steps():
    steps = years(utc("2023-11-06"), utc("2026-11-07"))
    assert [(a.date().isoformat(), b.date().isoformat()) for a, b in steps] == [
        ("2023-11-06", "2024-11-06"), ("2024-11-06", "2025-11-06"), ("2025-11-06", "2026-11-06"), ("2026-11-06", "2026-11-07")]


def test_files_counts_only_the_window_and_splits_vendored_and_tests(tmp_path):
    files = tmp_path / "files.jsonl"
    write_jsonl(files, [
        file_row("o/a", "c1", "2023-11-05T23:00:00+00:00", 1000, 1000),         # before the window
        file_row("o/a", "c2", "2024-01-01T10:00:00+02:00", 10, 4),
        file_row("o/a", "c2", "2024-01-01T10:00:00+02:00", 5, 0, is_test=True),  # same commit, a test file
        file_row("o/b", "c3", "2025-06-01T00:00:00+00:00", 100, 50, is_vendored=True),
        file_row("o/b", "c4", "2026-11-07T00:00:00+00:00", 7, 7),               # at --until: outside
    ])
    out = tmp_path / "out.json"
    main(["--files", str(files), "--churn", str(tmp_path / "none"), "--json", str(out)])
    r = json.loads(out.read_text())["files"]
    allpy = r["parts"]["all .py"]
    assert (allpy["lines_added"], allpy["lines_deleted"], allpy["lines_changed"], allpy["net"]) == (115, 54, 169, 61)
    assert (allpy["repositories"], allpy["commits"], allpy["rows"]) == (2, 2, 3)
    assert r["parts"]["without vendored or generated"]["lines_changed"] == 19
    assert r["parts"]["test files"]["lines_changed"] == 5
    assert [y["lines_changed"] for y in r["by_year"]] == [19, 150, 0, 0]
    assert allpy["top_10"][0] == {"full_name": "o/b", "lines_changed": 150}


def test_churn_is_dated_by_the_commit_rows_and_leaves_undated_repos_out(tmp_path):
    root = tmp_path / "corpus-authorship"
    (root / "r").mkdir(parents=True)
    ts = lambda d: int(utc(d).timestamp())
    write_jsonl(root / "r" / "o__a.jsonl", [
        {"full_name": "o/a", "commit_sha": "c1", "author_timestamp": ts("2022-01-01")},
        {"full_name": "o/a", "commit_sha": "c2", "author_timestamp": ts("2025-01-01")},
    ])
    churn = lambda sha, a, d, pa, pd: {"full_name": "o/a", "commit_sha": sha, "lines_added": a, "lines_deleted": d,
                                       "py_files_changed": int(pa + pd > 0), "py_lines_added": pa, "py_lines_deleted": pd}
    write_jsonl(root / "r" / "o__a.churn.jsonl", [churn("c1", 500, 0, 500, 0), churn("c2", 30, 10, 20, 5)])
    write_jsonl(root / "r" / "o__b.churn.jsonl", [churn("c9", 1, 1, 0, 0)])  # no commit rows for o/b
    out = tmp_path / "out.json"
    main(["--files", str(tmp_path / "none.jsonl"), "--churn", str(root), "--json", str(out)])
    r = json.loads(out.read_text())["churn"]
    assert r["parts"]["all files"]["lines_changed"] == 40
    assert r["parts"][".py files"]["lines_changed"] == 25
    assert r["missing_commit_rows"] == ["o__b"]
    assert [y["lines_changed"] for y in r["by_year"]] == [0, 40, 0, 0]
