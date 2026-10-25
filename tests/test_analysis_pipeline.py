"""Exercise the complete experiment chain on local git histories."""

from __future__ import annotations

import csv
import gzip
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

from analysis_experiments.common import read_json, read_jsonl, write_json
from analysis_experiments.demo import run_demo
from analysis_experiments.run import load_config, main, parser


class PipelineTests(unittest.TestCase):
    def test_offline_demo_collects_scans_reports_and_resumes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "demo"
            summary = run_demo(root)
            self.assertEqual(len(read_jsonl(root / "repos_selected.jsonl")), 4)
            snapshots = read_jsonl(root / "snapshots.jsonl")
            self.assertEqual(sum(row["kind"] == "current" for row in snapshots), 4)
            files = read_jsonl(root / "files.jsonl")
            history_ids = {
                row["snapshot_id"] for row in snapshots if row["kind"] == "history"
            }
            current_ids = {
                row["snapshot_id"] for row in snapshots if row["kind"] == "current"
            }
            self.assertTrue(
                any(
                    row["snapshot_id"] in history_ids
                    and row["file_path"] == "later_deleted.py"
                    for row in files
                )
            )
            self.assertFalse(
                any(
                    row["snapshot_id"] in current_ids
                    and row["file_path"] == "later_deleted.py"
                    for row in files
                )
            )
            self.assertTrue(any(row["python_floor"] == "3.6" for row in snapshots))
            self.assertTrue(any(row["python_floor"] == "3.10" for row in snapshots))

            reports = root / "reports"
            with gzip.open(root / "occurrences.csv.gz", "rt") as handle:
                exported = list(csv.DictReader(handle))
            self.assertTrue(exported)
            self.assertTrue(all(row["rule_python_version"] for row in exported))
            self.assertTrue(
                all(row["line_start"] and row["start_byte"] for row in exported)
            )
            self.assertIn(
                "Offline demonstration data", (reports / "index.html").read_text()
            )
            for experiment in (
                "models",
                "versions",
                "repositories",
                "history",
                "quality",
            ):
                directory = reports / experiment
                self.assertTrue(list(directory.glob("*.csv")), experiment)
                self.assertTrue(list(directory.glob("*.svg")), experiment)
            for plot in reports.rglob("*.svg"):
                self.assertEqual(
                    ET.parse(plot).getroot().tag, "{http://www.w3.org/2000/svg}svg"
                )
            with (reports / "models/model_agreement.csv").open() as handle:
                agreement = list(csv.DictReader(handle))
            numeric = next(
                row for row in agreement if row["idiom_id"] == "numeric-underscores"
            )
            self.assertEqual(float(numeric["exact_jaccard"]), 1.0)
            self.assertTrue(
                any(
                    row.get("status") == "skipped"
                    for row in read_json(root / "scan_index.json")["jobs"]
                )
            )

            original = read_json(root / "pins.json")
            run_demo(root)
            self.assertEqual(original, read_json(root / "pins.json"))
            self.assertTrue(
                all(
                    job.get("resumed")
                    for job in read_json(root / "scan_index.json")["jobs"]
                    if job["status"] != "skipped"
                )
            )
            self.assertTrue(summary)

    def test_later_stages_reuse_the_archived_pilot_config(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            args = parser().parse_args(
                [
                    "select",
                    "--output-root",
                    str(root),
                    "--repo-count",
                    "2",
                    "--no-history",
                ]
            )
            config = load_config(args)
            write_json(root / "experiment_config.json", config)
            resumed = load_config(
                parser().parse_args(["report", "--output-root", str(root)])
            )
            self.assertEqual(resumed["repo_count"], 2)
            self.assertFalse(resumed["history"]["enabled"])

    def test_missing_collection_is_a_clear_error(self):
        with tempfile.TemporaryDirectory() as temporary:
            with patch("analysis_experiments.run.ROOT", Path(temporary)):
                self.assertEqual(main(["scan", "--output-root", temporary]), 1)

    def test_explicit_config_resumes_its_original_resolved_history_end(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            config = load_config(
                parser().parse_args(["select", "--output-root", str(root)])
            )
            config["history"]["end"] = "2025-12-31"
            write_json(root / "experiment_config.json", config)
            explicit = dict(config, history={**config["history"], "end": None})
            source = root / "config.json"
            write_json(source, explicit)
            resumed = load_config(
                parser().parse_args(["collect", "--config", str(source)])
            )
            self.assertEqual(resumed["history"]["end"], "2025-12-31")


if __name__ == "__main__":
    unittest.main()
