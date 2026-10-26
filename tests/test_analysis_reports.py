"""Offline checks of occurrence matching, denominators, and censored history."""

from __future__ import annotations

import csv
import hashlib
import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from analysis_experiments import plots
from analysis_experiments.common import hash_json, read_json, write_json, write_jsonl
from analysis_experiments.reports import (
    deduplicate_occurrences,
    first_observed,
    generate_reports,
    jaccard,
    match_occurrences,
    span_iou,
    spearman,
)


def occurrence(
    start=10, end=20, *, file="a.py", snapshot="current-1", idiom="example", rules=None
):
    return {
        "snapshot_id": snapshot,
        "repo": "owner/one",
        "commit_sha": "commit-1",
        "file_path": file,
        "idiom_id": idiom,
        "start_byte": start,
        "end_byte": end,
        "line_start": 1,
        "line_end": 1,
        "col_start": start,
        "col_end": end,
        "matched_sha256": "matched",
        "rule_ids": rules or ["rule"],
        "form_statuses": ["modern"],
    }


class SpanMatchingTests(unittest.TestCase):
    def test_exact_duplicates_merge_but_overlaps_remain_distinct(self):
        rows = deduplicate_occurrences(
            [occurrence(rules=["a"]), occurrence(rules=["b"]), occurrence(11, 20)]
        )
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["rule_ids"], ["a", "b"])

    def test_one_to_one_never_transitively_merges_constructs(self):
        pairs, only_a, only_b = match_occurrences(
            [occurrence(0, 10), occurrence(10, 20)], [occurrence(0, 20)], 0.5
        )
        self.assertEqual(len(pairs), 1)
        self.assertEqual(len(only_a), 1)
        self.assertEqual(only_b, [])

    def test_matching_finds_cardinality_instead_of_greedy_assignment(self):
        # Left 0 can match either right; left 1 can only match right 0.
        pairs, only_a, only_b = match_occurrences(
            [occurrence(0, 10), occurrence(0, 5)],
            [occurrence(0, 8), occurrence(5, 10)],
            0.5,
        )
        self.assertEqual({(i, j) for i, j, _ in pairs}, {(0, 1), (1, 0)})
        self.assertEqual((only_a, only_b), ([], []))

    def test_large_matching_has_no_recursive_augment_limit(self):
        rows = [occurrence(index * 10, index * 10 + 5) for index in range(1600)]
        pairs, only_a, only_b = match_occurrences(rows, rows)
        self.assertEqual((len(pairs), only_a, only_b), (1600, [], []))

    def test_overlap_requires_same_file_snapshot_and_target(self):
        self.assertAlmostEqual(span_iou(occurrence(0, 10), occurrence(0, 20)), 0.5)
        self.assertEqual(span_iou(occurrence(), occurrence(file="b.py")), 0)
        self.assertEqual(span_iou(occurrence(), occurrence(snapshot="other")), 0)
        self.assertEqual(span_iou(occurrence(), occurrence(idiom="other")), 0)

    def test_empty_union_is_not_perfect_agreement(self):
        self.assertIsNone(jaccard(set(), set()))
        self.assertEqual(jaccard({1}, set()), 0)
        self.assertIsNone(spearman([0, 0], [0, 0]))
        self.assertAlmostEqual(spearman([0, 1, 2], [2, 1, 0]), -1)

    def test_censoring_excludes_unavailable_and_incomplete_negatives(self):
        def point(day, count, eligible=1, inventory=1):
            return {
                "snapshot_date": day,
                "occurrences": count,
                "eligible_files": eligible,
                "inventory_files": inventory,
                "commit_sha": day,
            }

        result = first_observed([point("2020-01-01", None, 0), point("2020-06-01", 1)])
        self.assertTrue(result["left_censored"])
        self.assertIsNone(result["last_negative_date"])
        result = first_observed([point("2020-01-01", 0), point("2020-06-01", 1)])
        self.assertFalse(result["left_censored"])
        self.assertEqual(result["last_negative_date"], "2020-01-01")
        result = first_observed([point("2020-01-01", 0, 1, 2), point("2020-06-01", 1)])
        self.assertTrue(result["left_censored"])


class ReportIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.addCleanup(self.temporary.cleanup)
        self.rulesets = []
        for run, version in (("a", "3.8"), ("a", "3.15"), ("b", "3.15")):
            rules = [
                {
                    "rule_id": target,
                    "idiom_id": target,
                    "pep": 1,
                    "valid": True,
                    "config_hash": target,
                    "metadata_hash": version,
                    "structural_complexity": 1,
                }
                for target in ("example", "empty", "broken")
            ]
            if run == "a":
                rules.append(
                    {
                        "rule_id": "bad",
                        "idiom_id": "broken",
                        "pep": 1,
                        "valid": False,
                        "error": "invalid rule",
                    }
                )
            self.rulesets.append(
                {
                    "ruleset_id": f"{run}-{version}",
                    "run_id": run,
                    "model_id": f"model-{run}",
                    "python_version": version,
                    "digest": f"digest-{run}-{version}",
                    "rules": rules,
                }
            )
        write_json(self.root / "rulesets.json", {"rulesets": self.rulesets})
        self.snapshots = [
            {
                "snapshot_id": "current-1",
                "repo": "owner/one",
                "commit_sha": "commit-1",
                "snapshot_date": "2022-01-01",
                "kind": "current",
                "status": "ok",
                "python_floor": "3.8",
            },
            {
                "snapshot_id": "current-2",
                "repo": "owner/two",
                "commit_sha": "commit-2",
                "snapshot_date": "2022-01-01",
                "kind": "current",
                "status": "ok",
                "python_floor": None,
            },
            {
                "snapshot_id": "prehistory",
                "repo": "owner/one",
                "commit_sha": None,
                "snapshot_date": "2019-01-01",
                "kind": "history",
                "status": "before_repository_history",
            },
            {
                "snapshot_id": "h1",
                "repo": "owner/one",
                "commit_sha": "old",
                "snapshot_date": "2020-01-01",
                "kind": "history",
                "status": "ok",
            },
            {
                "snapshot_id": "h2",
                "repo": "owner/one",
                "commit_sha": "old",
                "snapshot_date": "2020-06-01",
                "kind": "history",
                "status": "ok",
            },
            {
                "snapshot_id": "h3",
                "repo": "owner/one",
                "commit_sha": "new",
                "snapshot_date": "2021-01-01",
                "kind": "history",
                "status": "ok",
                "python_floor": "3.10",
            },
            {
                "snapshot_id": "h4",
                "repo": "owner/one",
                "commit_sha": "new",
                "snapshot_date": "2021-06-01",
                "kind": "history",
                "status": "ok",
                "python_floor": "3.10",
            },
        ]
        write_jsonl(self.root / "snapshots.jsonl", self.snapshots)
        write_jsonl(
            self.root / "repos_selected.jsonl",
            [
                {"full_name": "owner/one", "star_stratum": "high", "domain": "web"},
                {"full_name": "owner/two", "star_stratum": "low"},
            ],
        )
        files = []
        for snapshot in self.snapshots:
            sid = snapshot["snapshot_id"]
            paths = (
                []
                if sid == "prehistory"
                else ["a.py", "b.py"] if sid == "current-1" else ["zero.py"]
            )
            files.extend(
                {
                    "snapshot_id": sid,
                    "repo": snapshot["repo"],
                    "file_path": path,
                    "sloc": 10,
                }
                for path in paths
            )
        write_jsonl(self.root / "files.jsonl", files)
        jobs = []
        for ruleset in self.rulesets:
            for snapshot in self.snapshots:
                if snapshot["snapshot_id"] == "prehistory" or (
                    snapshot["kind"] == "history"
                    and ruleset["python_version"] != "3.15"
                ):
                    continue
                rid, sid = ruleset["ruleset_id"], snapshot["snapshot_id"]
                folder = self.root / "scans" / rid / sid
                states = [
                    {
                        "file_path": file["file_path"],
                        "status": (
                            "parse_error"
                            if rid.startswith("b-") and file["file_path"] == "b.py"
                            else "ok"
                        ),
                        "failed_idioms": [],
                    }
                    for file in files
                    if file["snapshot_id"] == sid
                ]
                hits = []
                if sid == "current-1":
                    hits = [occurrence(10 if rid.startswith("a-") else 8, 20)]
                    if rid.startswith("a-"):
                        hits.extend(
                            [
                                occurrence(10, 20, rules=["duplicate"]),
                                occurrence(file="b.py"),
                            ]
                        )
                if sid in {"h3", "h4"}:
                    hits = [occurrence(snapshot=sid, file="zero.py")]
                for hit in hits:
                    hit.update(
                        ruleset_id=rid,
                        commit_sha=snapshot["commit_sha"],
                        repo=snapshot["repo"],
                    )
                write_jsonl(folder / "occurrences.jsonl", hits)
                write_jsonl(folder / "file_status.jsonl", states)
                paths = {
                    "occurrences_path": str(
                        (folder / "occurrences.jsonl").relative_to(self.root)
                    ),
                    "file_status_path": str(
                        (folder / "file_status.jsonl").relative_to(self.root)
                    ),
                    "status_path": str((folder / "status.json").relative_to(self.root)),
                }
                status = {
                    "status": (
                        "partial"
                        if any(s["status"] == "parse_error" for s in states)
                        else "complete"
                    ),
                    "ruleset_id": rid,
                    "snapshot_id": sid,
                    "ruleset_digest": ruleset["digest"],
                    "inventory_digest": hash_json(
                        sorted(
                            (file["file_path"], None, None)
                            for file in files
                            if file["snapshot_id"] == sid
                        )
                    ),
                    "artifact_sha256": {
                        "occurrences": hashlib.sha256(
                            (folder / "occurrences.jsonl").read_bytes()
                        ).hexdigest(),
                        "file_status": hashlib.sha256(
                            (folder / "file_status.jsonl").read_bytes()
                        ).hexdigest(),
                    },
                }
                write_json(folder / "status.json", status)
                jobs.append({"ruleset_id": rid, "snapshot_id": sid, **paths})
        write_json(self.root / "scan_index.json", {"jobs": jobs})

    def csv(self, path):
        with (self.root / "reports" / path).open() as handle:
            return list(csv.DictReader(handle))

    def test_end_to_end_reports_include_zeros_but_exclude_failures(self):
        summary = generate_reports(self.root)
        self.assertEqual(summary["counts"]["current_unique_snapshots"], 2)
        agreement = self.csv("models/model_agreement.csv")
        example = next(row for row in agreement if row["idiom_id"] == "example")
        self.assertEqual(
            example["common_files"], "2"
        )  # a.py + zero.py; not failed b.py
        self.assertEqual(
            (example["occurrences_a"], example["occurrences_b"]), ("1", "1")
        )
        self.assertEqual(float(example["exact_jaccard"]), 0)
        self.assertEqual(float(example["overlap_jaccard"]), 1)
        self.assertEqual(
            next(row for row in agreement if row["idiom_id"] == "empty")[
                "exact_jaccard"
            ],
            "",
        )
        self.assertEqual(
            next(row for row in agreement if row["idiom_id"] == "broken")["status"],
            "missing_or_invalid_detector",
        )
        cells = self.csv("repositories/repo_idiom_prevalence.csv")
        zero = next(
            row
            for row in cells
            if row["repo"] == "owner/two"
            and row["run_id"] == "a"
            and row["idiom_id"] == "example"
        )
        self.assertEqual(
            (zero["eligible_files"], zero["occurrences"], zero["file_prevalence"]),
            ("1", "0", "0.0"),
        )
        broken = next(
            row for row in cells if row["run_id"] == "a" and row["idiom_id"] == "broken"
        )
        self.assertEqual((broken["eligible_files"], broken["occurrences"]), ("0", ""))
        for path in (self.root / "reports").rglob("*.svg"):
            ET.parse(path)

    def test_history_deduplicates_commits_and_exports_censoring(self):
        generate_reports(self.root, experiments=["history"])
        row = next(
            row
            for row in self.csv("history/first_observed_use.csv")
            if row["run_id"] == "a" and row["idiom_id"] == "example"
        )
        self.assertEqual(
            (row["first_observed_date"], row["last_negative_date"]),
            ("2021-01-01", "2020-01-01"),
        )
        self.assertEqual(row["eligible_snapshots"], "2")
        self.assertEqual(row["left_censored"], "False")
        times = self.csv("history/adoption_timeseries.csv")
        self.assertEqual(
            next(
                r
                for r in times
                if r["run_id"] == "a"
                and r["idiom_id"] == "example"
                and r["snapshot_id"] == "h2"
            )["repeated_commit"],
            "True",
        )
        self.assertEqual(
            next(r for r in times if r["snapshot_id"] == "prehistory")["occurrences"],
            "",
        )

    def test_modified_artifact_and_stale_rule_digest_are_rejected(self):
        index = read_json(self.root / "scan_index.json")
        path = self.root / index["jobs"][0]["occurrences_path"]
        with path.open("a") as handle:
            handle.write("\n")
        with self.assertRaisesRegex(ValueError, "artifact hash mismatch"):
            generate_reports(self.root)
        status_path = self.root / index["jobs"][1]["status_path"]
        status = read_json(status_path)
        status["ruleset_digest"] = "wrong"
        write_json(status_path, status)
        # Restore artifact so the next stale input is the first failure.
        path.write_bytes(path.read_bytes()[:-1])
        with self.assertRaisesRegex(ValueError, "ruleset digest"):
            generate_reports(self.root)

    def test_index_and_status_hash_disagreement_is_rejected(self):
        index = read_json(self.root / "scan_index.json")
        index["jobs"][0]["artifact_sha256"] = {"occurrences": "0" * 64}
        write_json(self.root / "scan_index.json", index)
        with self.assertRaisesRegex(ValueError, "index/status artifact hash mismatch"):
            generate_reports(self.root)

    def test_individual_experiment_scope_and_missing_history(self):
        summary = generate_reports(self.root, experiments=["versions"])
        self.assertEqual(summary["experiments"], ["quality", "versions"])
        self.assertFalse((self.root / "reports/models").exists())
        self.assertTrue((self.root / "reports/versions/registry_growth.svg").exists())
        self.assertTrue((self.root / "reports/quality/scan_quality.csv").exists())
        self.assertEqual(
            read_json(self.root / "reports/versions/generation_effort_status.json")[
                "status"
            ],
            "unavailable",
        )
        with self.assertRaisesRegex(ValueError, "Unknown report"):
            generate_reports(self.root, experiments=["unknown"])

    def test_partial_target_failures_restrict_counts_and_cooccurrence(self):
        index = read_json(self.root / "scan_index.json")
        job = next(
            row
            for row in index["jobs"]
            if row["ruleset_id"] == "b-3.15" and row["snapshot_id"] == "current-1"
        )
        states = [
            {"file_path": "a.py", "status": "rule_error", "failed_idioms": ["empty"]},
            {"file_path": "b.py", "status": "ok", "failed_idioms": []},
        ]
        write_jsonl(self.root / job["file_status_path"], states)
        hits = [occurrence(8, 20)] + [
            occurrence(file=file, idiom="empty") for file in ("a.py", "b.py")
        ]
        for row in hits:
            row["ruleset_id"] = "b-3.15"
        write_jsonl(self.root / job["occurrences_path"], hits)
        status_path = self.root / job["status_path"]
        status = read_json(status_path)
        for name in ("occurrences", "file_status"):
            status["artifact_sha256"][name] = hashlib.sha256(
                (self.root / job[f"{name}_path"]).read_bytes()
            ).hexdigest()
        write_json(status_path, status)
        generate_reports(self.root, experiments=["repositories"])
        cells = self.csv("repositories/repo_idiom_prevalence.csv")
        cell = next(
            row
            for row in cells
            if row["run_id"] == "b"
            and row["repo"] == "owner/one"
            and row["idiom_id"] == "empty"
        )
        self.assertEqual(
            (cell["eligible_files"], cell["occurrences"], cell["matched_files"]),
            ("1", "1", "1"),
        )
        co = next(
            row
            for row in self.csv("repositories/idiom_cooccurrence.csv")
            if row["run_id"] == "b"
            and {row["idiom_a"], row["idiom_b"]} == {"empty", "example"}
        )
        self.assertEqual((co["files_both"], co["files_either"]), ("0", "1"))
        self.assertEqual(float(co["file_jaccard"]), 0.0)


class PlotTests(unittest.TestCase):
    def test_svg_escapes_names_and_orders_versions_numerically(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plot.svg"
            plots.lines(
                path,
                "<registered & forms>",
                {"A&B": [("3.15", 3), ("3.8", 1), ("3.10", 2)]},
            )
            ET.parse(path)
            value = path.read_text()
            self.assertIn("&lt;registered &amp; forms&gt;", value)
            self.assertLess(
                value.index('rotate(40)">3.8<'), value.index('rotate(40)">3.10<')
            )
            self.assertLess(
                value.index('rotate(40)">3.10<'), value.index('rotate(40)">3.15<')
            )


if __name__ == "__main__":
    unittest.main()
