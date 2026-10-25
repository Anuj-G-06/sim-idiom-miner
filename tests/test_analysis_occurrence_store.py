"""Disk-backed reporting must preserve spans, failures, and resumable input checks."""

from __future__ import annotations

import csv
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from analysis_experiments.common import (
    atomic_csv_writer,
    read_json,
    write_csv,
    write_json,
    write_jsonl,
)
from analysis_experiments import occurrence_store
from analysis_experiments.occurrence_store import (
    OccurrenceStore,
    build_occurrence_store,
)


class OccurrenceStoreTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.jobs = []
        for rid in ("a", "b"):
            self.save_job(rid, [self.hit(rid, 0, 10), self.hit(rid, 15, 20)])

    def hit(self, rid, start, end, **fields):
        return {
            "ruleset_id": rid,
            "snapshot_id": "s",
            "file_path": "example.py",
            "idiom_id": "example",
            "start_byte": start,
            "end_byte": end,
            "line_start": 1,
            "line_end": 1,
            "col_start": start,
            "col_end": end,
            "rule_ids": ["one"],
            "form_statuses": ["modern"],
            **fields,
        }

    def save_job(self, rid, rows):
        path = self.root / f"{rid}.jsonl"
        write_jsonl(path, rows)
        job = {
            "ruleset_id": rid,
            "snapshot_id": "s",
            "occurrences_path": path.name,
            "occurrence_count": len(rows),
            "artifact_sha256": {
                "occurrences": hashlib.sha256(path.read_bytes()).hexdigest()
            },
        }
        self.jobs = [row for row in self.jobs if row["ruleset_id"] != rid] + [job]
        write_json(self.root / "scan_index.json", {"jobs": self.jobs})

    def test_ordered_spans_merge_duplicates_and_summary_counts_match(self):
        self.save_job(
            "a",
            [
                self.hit("a", 15, 20),
                self.hit("a", 0, 10),
                self.hit("a", 0, 10, rule_ids=["two"], form_statuses=["legacy"]),
                self.hit("a", 1, 10),
            ],
        )
        manifest = build_occurrence_store(self.root, progress=False, batch_size=2)
        with OccurrenceStore(manifest["database"]) as store:
            rows = list(store.iter_hits("a", "s", "example"))
            self.assertEqual(
                [(row["start_byte"], row["end_byte"]) for row in rows],
                [(0, 10), (1, 10), (15, 20)],
            )
            self.assertEqual(rows[0]["rule_ids"], ["one", "two"])
            self.assertEqual(rows[0]["form_statuses"], ["legacy", "modern"])
            self.assertEqual(store.count_hits("a", "s", "example"), 3)
            self.assertEqual(store.occurrence_count("a", "s"), 3)
            self.assertEqual(store.hit_files("a", "s", "example"), {"example.py"})
            self.assertEqual(store.count_hits("a", "s", "example", set()), 0)
            # A large domain must not overflow SQLite's parameter limit.
            domain = {f"file-{i}.py" for i in range(40_000)} | {"example.py"}
            self.assertEqual(store.count_hits("a", "s", "example", domain), 3)

    def test_coordinate_fallback_and_byte_spans_remain_separate(self):
        self.save_job(
            "a",
            [
                self.hit("a", None, None, col_start=2, col_end=5),
                self.hit("a", 2, 5),
                self.hit("a", None, None, col_start=2, col_end=5, rule_ids=["two"]),
            ],
        )
        manifest = build_occurrence_store(self.root, progress=False)
        with OccurrenceStore(manifest["database"]) as store:
            rows = list(store.iter_hits("a", "s", "example"))
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["start_byte"], 2)
            self.assertIsNone(rows[1]["start_byte"])
            self.assertEqual(store.count_hits("a", "s", "example"), 2)

    def test_reuse_verifies_sources_and_changed_jobs_replace_only_their_rows(self):
        initial = build_occurrence_store(self.root, progress=False)
        resumed = build_occurrence_store(self.root, progress=False)
        self.assertEqual((resumed["imported_jobs"], resumed["verified_jobs"]), (0, 2))
        self.save_job("a", [self.hit("a", 3, 8)])
        changed = build_occurrence_store(self.root, progress=False)
        self.assertEqual((changed["imported_jobs"], changed["verified_jobs"]), (1, 1))
        with OccurrenceStore(initial["database"]) as store:
            self.assertEqual(store.occurrence_count("a", "s"), 1)
            self.assertEqual(store.occurrence_count("b", "s"), 2)
        with (self.root / "a.jsonl").open("a") as stream:
            stream.write("\n")
        with self.assertRaisesRegex(ValueError, "artifact hash mismatch"):
            build_occurrence_store(self.root, progress=False)

    def test_interrupted_import_resumes_completed_jobs(self):
        original = occurrence_store._import_job

        def interrupted(connection, job, *args, **kwargs):
            if job["ruleset_id"] == "b":
                raise KeyboardInterrupt
            return original(connection, job, *args, **kwargs)

        with patch.object(occurrence_store, "_import_job", interrupted):
            with self.assertRaises(KeyboardInterrupt):
                build_occurrence_store(self.root, progress=False)
        with self.assertRaisesRegex(ValueError, "not complete"):
            OccurrenceStore(self.root / "occurrence_store.sqlite3")
        resumed = build_occurrence_store(self.root, progress=False)
        self.assertEqual((resumed["imported_jobs"], resumed["verified_jobs"]), (1, 1))
        with OccurrenceStore(resumed["database"]) as store:
            self.assertEqual(store.occurrence_count("a", "s"), 2)
            self.assertEqual(store.occurrence_count("b", "s"), 2)

    def test_removed_jobs_do_not_leak_into_queries(self):
        build_occurrence_store(self.root, progress=False)
        write_json(self.root / "scan_index.json", {"jobs": self.jobs[:1]})
        manifest = build_occurrence_store(self.root, progress=False)
        self.assertEqual(manifest["removed_jobs"], 1)
        with OccurrenceStore(manifest["database"]) as store:
            self.assertEqual(store.occurrence_count("b", "s"), 0)


class StreamingCSVTests(unittest.TestCase):
    def test_schema_supplied_generators_are_consumed_after_writer_opens(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / "rows.csv"

            def rows():
                self.assertTrue(list(root.glob(".rows.csv.*")))
                for i in range(10):
                    yield {"index": i}

            write_csv(path, rows(), ["index"])
            with path.open() as stream:
                self.assertEqual(len(list(csv.DictReader(stream))), 10)

    def test_interrupted_csv_keeps_previous_complete_artifact(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "rows.csv"
            write_csv(path, [{"index": "previous"}], ["index"])
            before = path.read_bytes()
            with self.assertRaises(KeyboardInterrupt):
                with atomic_csv_writer(path, ["index"]) as emit:
                    emit({"index": "partial"})
                    raise KeyboardInterrupt
            self.assertEqual(path.read_bytes(), before)
            self.assertFalse(list(path.parent.glob(".rows.csv.*")))


if __name__ == "__main__":
    unittest.main()
