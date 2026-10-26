"""Offline acquisition checks: sampling, frozen refs, and historical trees."""

from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from analysis_experiments.common import read_json, read_jsonl, write_jsonl
from analysis_experiments.selection import select_repositories
from analysis_experiments.snapshots import (
    _dates,
    _python_floor,
    _read_blobs,
    _tree,
    collect_snapshots,
)


class SelectionTests(unittest.TestCase):
    def test_balanced_selection_is_order_invariant_seeded_and_frozen(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            candidates = [
                {"full_name": f"org/repo{band}_{index}", "stars": stars}
                for band, stars in enumerate((600, 1500, 6000, 20000))
                for index in range(8)
            ]
            source = root / "candidates.jsonl"
            write_jsonl(source, candidates)
            selected = select_repositories(source, root / "first", count=12, seed=17)
            self.assertEqual(
                {
                    row["star_band"]: sum(
                        item["star_band"] == row["star_band"] for item in selected
                    )
                    for row in selected
                },
                {"500_999": 3, "1000_2499": 3, "2500_9999": 3, "10000_plus": 3},
            )
            write_jsonl(source, reversed(candidates))
            self.assertEqual(
                selected,
                select_repositories(source, root / "second", count=12, seed=17),
            )
            self.assertEqual(
                selected, select_repositories(source, root / "first", count=12, seed=17)
            )
            changed = select_repositories(source, root / "third", count=12, seed=18)
            self.assertNotEqual(selected, changed)
            with self.assertRaisesRegex(ValueError, "frozen"):
                select_repositories(source, root / "first", count=12, seed=18)

    def test_short_strata_redistribute_duplicates_collapse_and_shortage_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "candidates.jsonl"
            rows = [{"full_name": "org/small", "stars": 500}] + [
                {"full_name": f"org/large{index}", "stars": 3000} for index in range(9)
            ]
            rows += [dict(rows[0]), {"full_name": "ORG/SMALL", "stars": 500}]
            write_jsonl(source, rows)
            selected = select_repositories(source, root / "selected", count=8)
            self.assertEqual(len(selected), 8)
            self.assertEqual(len({row["full_name"].lower() for row in selected}), 8)
            self.assertEqual(sum(row["star_band"] == "500_999" for row in selected), 1)
            self.assertEqual(
                read_json(root / "selected" / "selection.json")["unique_candidates"], 10
            )
            with self.assertRaisesRegex(ValueError, "only 10 unique"):
                select_repositories(source, root / "short", count=11)

    def test_invalid_repository_names_are_rejected_before_selection(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "candidates.jsonl"
            write_jsonl(source, [{"full_name": "org/../../elsewhere", "stars": 3000}])
            with self.assertRaises(ValueError):
                select_repositories(source, root / "selected", count=1)


class SnapshotTests(unittest.TestCase):
    def test_git_tree_preserves_unicode_and_rejects_non_utf8_paths_explicitly(self):
        blob = "a" * 40
        valid = f"100644 blob {blob}\tmodules/café.py\0".encode("utf-8")
        with patch("analysis_experiments.snapshots._git", return_value=valid):
            self.assertEqual(
                _tree(Path("local"), "b" * 40, False),
                {"modules/café.py": (blob, "100644")},
            )
        invalid = f"100644 blob {blob}\tmodules/".encode() + b"\xff.py\0"
        with patch("analysis_experiments.snapshots._git", return_value=invalid):
            with self.assertRaisesRegex(
                ValueError, r"Non-UTF-8 Git path.*modules/\\xff.py"
            ):
                _tree(Path("local"), "b" * 40, False)

    def _git(self, root, *args, date=None):
        env = dict(os.environ)
        if date:
            env.update(GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
        completed = subprocess.run(
            ["git", "-C", str(root), *args],
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        return completed.stdout.strip()

    def _initialize(self, root):
        root.mkdir()
        self._git(root, "init", "-q", "--initial-branch=main")
        self._git(root, "config", "user.email", "experiment@example.invalid")
        self._git(root, "config", "user.name", "Offline acquisition test")

    def _commit(self, root, message, date):
        self._git(root, "add", "--all")
        self._git(root, "commit", "-q", "-m", message, date=date)
        return self._git(root, "rev-parse", "HEAD")

    def test_pins_current_head_and_reads_deleted_historical_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            repo = root / "repo"
            self._initialize(repo)
            (repo / "deleted.py").write_text("first = 1\n", encoding="utf-8")
            (repo / "pyproject.toml").write_text(
                '[project]\nrequires-python = ">=3.8"\n', encoding="utf-8"
            )
            early = self._commit(repo, "early", "2020-01-01T10:00:00+00:00")
            (repo / "deleted.py").unlink()
            (repo / "current.py").write_text("latest = 2\n", encoding="utf-8")
            (repo / "tests").mkdir()
            (repo / "tests" / "test_current.py").write_text(
                "assert True\n", encoding="utf-8"
            )
            (repo / "pyproject.toml").write_text(
                '[project]\nrequires-python = ">=3.10"\n', encoding="utf-8"
            )
            frozen = self._commit(repo, "current", "2021-01-01T10:00:00+00:00")
            selected = [
                {
                    "full_name": "offline/project",
                    "clone_path": str(repo),
                    "default_branch": "main",
                }
            ]
            output = root / "experiment"
            options = dict(
                history_start="2019-06-01",
                history_end="2021-06-01",
                interval_months=6,
                history_repos=1,
                allow_network=False,
            )
            snapshots = collect_snapshots(selected, output, root / "cache", **options)
            current = next(row for row in snapshots if row["kind"] == "current")
            self.assertEqual(current["commit_sha"], frozen)
            self.assertEqual(current["python_floor"], "3.10")
            history = next(
                row for row in snapshots if row["snapshot_date"] == "2020-06-01"
            )
            self.assertEqual(history["commit_sha"], early)
            self.assertEqual(history["python_floor"], "3.8")
            self.assertTrue(
                any(row["status"] == "before_repository_history" for row in snapshots)
            )
            files = read_jsonl(output / "files.jsonl")
            self.assertEqual(
                [
                    row["file_path"]
                    for row in files
                    if row["snapshot_id"] == history["snapshot_id"]
                ],
                ["deleted.py"],
            )
            self.assertEqual(
                [
                    row["file_path"]
                    for row in files
                    if row["snapshot_id"] == current["snapshot_id"]
                ],
                ["current.py"],
            )
            historical_file = next(
                row for row in files if row["snapshot_id"] == history["snapshot_id"]
            )
            self.assertEqual(
                (output / historical_file["source_path"]).read_text(), "first = 1\n"
            )
            # Advancing a local branch must not change a resumed experiment.
            (repo / "current.py").write_text("latest = 999\n", encoding="utf-8")
            self._commit(repo, "advanced", "2022-01-01T10:00:00+00:00")
            repeated = collect_snapshots(selected, output, root / "cache", **options)
            self.assertEqual(snapshots, repeated)
            self.assertEqual(files, read_jsonl(output / "files.jsonl"))
            with self.assertRaisesRegex(ValueError, "frozen"):
                collect_snapshots(
                    selected,
                    output,
                    root / "cache",
                    **dict(options, include_tests=True),
                )

    def test_snapshot_metadata_precedence_and_calendar_dates(self):
        metadata = {
            "pyproject.toml": '[project]\nrequires-python = ">=3.10"\nclassifiers = ["Programming Language :: Python :: 3.8"]\n',
            ".github/workflows/test.yml": 'python-version: ["3.7", "3.12"]\n',
        }
        self.assertEqual(_python_floor(metadata), ("3.10", "declared:pyproject.toml"))
        self.assertEqual(
            _python_floor({"setup.cfg": "[options]\npython_requires = >=3.9\n"}),
            ("3.9", "declared:setup.cfg"),
        )
        self.assertEqual(
            _python_floor(
                {".github/workflows/test.yml": metadata[".github/workflows/test.yml"]}
            ),
            ("3.7", "ci:.github/workflows/test.yml"),
        )
        self.assertEqual(_python_floor({}), (None, None))
        self.assertEqual(
            [value.isoformat() for value in _dates("2020-01-31", "2020-07-31", 1)],
            [
                "2020-01-31",
                "2020-02-29",
                "2020-03-31",
                "2020-04-30",
                "2020-05-31",
                "2020-06-30",
                "2020-07-31",
            ],
        )

    def test_partial_clone_blobs_are_batched_and_offline_mode_never_fetches(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            origin = root / "origin"
            self._initialize(origin)
            (origin / "first.py").write_text("first = 1\n", encoding="utf-8")
            (origin / "second.py").write_text("second = 2\n", encoding="utf-8")
            self._commit(origin, "source", "2020-01-01T10:00:00+00:00")
            self._git(origin, "config", "uploadpack.allowFilter", "true")
            first = self._git(origin, "rev-parse", "HEAD:first.py")
            second = self._git(origin, "rev-parse", "HEAD:second.py")
            clone = root / "clone"
            self._git(
                root,
                "clone",
                "--quiet",
                "--no-checkout",
                "--filter=blob:none",
                origin.as_uri(),
                str(clone),
            )
            with self.assertRaisesRegex(RuntimeError, "network access is disabled"):
                _read_blobs(clone, [first, second], allow_network=False)
            blobs = _read_blobs(clone, [first, second], allow_network=True)
            self.assertEqual(blobs, {first: b"first = 1\n", second: b"second = 2\n"})
            self.assertEqual(
                _read_blobs(clone, [first, second], allow_network=False), blobs
            )


if __name__ == "__main__":
    unittest.main()
