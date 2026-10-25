"""Occurrence coordinates, comparability failures, and resume boundaries."""

from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path

import yaml

from analysis_experiments.common import read_jsonl
from analysis_experiments.scanner import discover_rulesets, scan_snapshots


class ScannerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.rules_root = self.root / "rules"
        self.folder = self.rules_root / "example-model-eval" / "3.15"
        self.folder.mkdir(parents=True)
        self.output = self.root / "experiment"
        self.output.mkdir()

    def rule(
        self,
        filename="identifier",
        *,
        rule_id=None,
        idiom="typing",
        config=None,
        **metadata,
    ):
        doc = {
            "id": rule_id or filename,
            "language": "python",
            "metadata": {
                "idiom_id": idiom,
                "pep": "484",
                "modern_from": "3.5",
                **metadata,
            },
            "rule": config or {"kind": "identifier"},
        }
        path = self.folder / f"{filename}.yml"
        path.write_text(yaml.safe_dump(doc), encoding="utf-8")
        return path

    def inventory(
        self, source="é = 1; x = 2\n", *, snapshot_id="current", kind="current"
    ):
        encoded = source.encode("utf-8")
        digest = hashlib.sha256(encoded).hexdigest()
        source_path = self.output / "sources" / f"{digest}.py"
        source_path.parent.mkdir(exist_ok=True)
        source_path.write_bytes(encoded)
        snapshot = {
            "snapshot_id": snapshot_id,
            "repo": "owner/project",
            "commit_sha": "a" * 40,
            "kind": kind,
            "status": "ok",
        }
        file = {
            **snapshot,
            "file_path": "source.py",
            "source_path": str(source_path.relative_to(self.output)),
            "content_sha256": digest,
            "sloc": 1,
        }
        return snapshot, file

    def run_scan(self, source="é = 1; x = 2\n"):
        rulesets = discover_rulesets(self.rules_root)
        snapshot, file = self.inventory(source)
        index = scan_snapshots(rulesets, [snapshot], [file], self.output)
        job = index["jobs"][0]
        occurrences = read_jsonl(self.output / job["occurrences_path"])
        states = read_jsonl(self.output / job["file_status_path"])
        return rulesets, snapshot, file, job, occurrences, states

    def test_utf8_offsets_are_bytes_but_columns_are_unicode_and_duplicates_pool(self):
        self.rule("first")
        self.rule("second")
        rulesets, _, _, job, occurrences, states = self.run_scan()
        self.assertEqual(rulesets[0]["model_id"], "example-model")
        self.assertEqual(job["occurrence_count"], 2)
        self.assertEqual(states[0]["status"], "ok")
        self.assertEqual(
            states[0]["content_sha256"],
            hashlib.sha256("é = 1; x = 2\n".encode()).hexdigest(),
        )
        self.assertEqual(occurrences[0]["rule_ids"], ["first", "second"])
        self.assertEqual(
            (occurrences[0]["start_byte"], occurrences[0]["end_byte"]), (0, 2)
        )
        self.assertEqual(
            (occurrences[1]["col_start"], occurrences[1]["start_byte"]), (7, 8)
        )
        self.assertEqual(
            occurrences[1]["matched_sha256"], hashlib.sha256(b"x").hexdigest()
        )

    def test_invalid_preflight_rules_are_logged_and_invalidate_only_target(self):
        self.rule("good")
        self.rule(
            "bad", idiom="different-target", config={"kind": "no_such_python_kind"}
        )
        _, _, _, job, occurrences, states = self.run_scan()
        self.assertEqual(job["status"], "partial")
        errors = read_jsonl(self.output / job["rule_errors_path"])
        self.assertEqual(errors[0]["phase"], "preflight")
        self.assertEqual(states[0]["failed_idioms"], ["different-target"])
        self.assertTrue(all(row["target_complete"] for row in occurrences))

    def test_parser_error_and_missing_recovery_nodes_never_become_negatives(self):
        self.rule()
        for source in ("value = )\n", "def broken(:\n"):
            with self.subTest(source=source):
                _, _, _, job, occurrences, states = self.run_scan(source)
                self.assertEqual(occurrences, [])
                self.assertEqual(states[0]["status"], "parse_error")
                self.assertEqual(job["included_files"], 0)
                self.assertEqual(job["parse_failed_files"], 1)

    def test_resume_checks_rules_inventory_and_source_integrity(self):
        rule_path = self.rule()
        rulesets, snapshot, file, first, _, _ = self.run_scan()
        second = scan_snapshots(rulesets, [snapshot], [file], self.output)["jobs"][0]
        self.assertFalse(first["resumed"])
        self.assertTrue(second["resumed"])
        source = self.output / file["source_path"]
        source.write_text("changed = 5\n", encoding="utf-8")
        changed = scan_snapshots(rulesets, [snapshot], [file], self.output)["jobs"][0]
        self.assertFalse(changed["resumed"])
        self.assertEqual(changed["source_failed_files"], 1)
        doc = yaml.safe_load(rule_path.read_text())
        doc["metadata"]["description"] = "metadata-only change"
        rule_path.write_text(yaml.safe_dump(doc), encoding="utf-8")
        new = discover_rulesets(self.rules_root)
        self.assertNotEqual(new[0]["digest"], rulesets[0]["digest"])
        self.assertEqual(new[0]["config_digest"], rulesets[0]["config_digest"])

    def test_legacy_metadata_is_preserved_unknown_dates_never_default_modern(self):
        self.rule("old", legacy_from="3.10")
        self.rule("unknown", modern_from=None)
        self.rule("future", modern_from="3.16")
        rulesets, _, _, _, occurrences, _ = self.run_scan()
        statuses = {
            r["rule_id"]: r["form_status_at_snapshot"] for r in rulesets[0]["rules"]
        }
        self.assertEqual(
            statuses,
            {"old": "legacy", "unknown": "unknown", "future": "not_yet_introduced"},
        )
        self.assertEqual(
            occurrences[0]["form_statuses"], ["legacy", "not_yet_introduced", "unknown"]
        )

    def test_duplicate_ids_and_missing_metadata_are_visible(self):
        self.rule("one", rule_id="duplicate")
        self.rule("two", rule_id="duplicate")
        (self.folder / "unattributed.yml").write_text(
            "id: bad\nrule:\n  kind: identifier\n", encoding="utf-8"
        )
        rulesets = discover_rulesets(self.rules_root)
        self.assertEqual(rulesets[0]["invalid_rule_count"], 3)
        self.assertEqual(rulesets[0]["valid_idioms"], [])
        self.assertTrue(rulesets[0]["has_unattributed_errors"])
        with self.assertRaisesRegex(ValueError, "versions not found"):
            discover_rulesets(self.rules_root, versions=["3.12"])
        with self.assertRaisesRegex(ValueError, "runs not found"):
            discover_rulesets(self.rules_root, runs=["missing"])

    def test_runtime_rule_failure_retains_failed_domain(self):
        self.rule()
        rulesets = discover_rulesets(self.rules_root)
        snapshot, file = self.inventory()
        # Discovery compiled the genuine config; now simulate a runtime failure.
        rulesets[0]["rules"][0]["config"] = {"rule": {"kind": "does_not_exist"}}
        job = scan_snapshots(rulesets, [snapshot], [file], self.output)["jobs"][0]
        states = read_jsonl(self.output / job["file_status_path"])
        errors = read_jsonl(self.output / job["rule_errors_path"])
        self.assertEqual(states[0]["status"], "rule_error")
        self.assertEqual(states[0]["failed_idioms"], ["typing"])
        self.assertEqual(errors[0]["phase"], "runtime")

    def test_non_utf8_source_has_explicit_excluded_status(self):
        self.rule()
        rulesets = discover_rulesets(self.rules_root)
        snapshot, file = self.inventory()
        raw = b"# coding: latin-1\nname = 'caf\xe9'\n"
        (self.output / file["source_path"]).write_bytes(raw)
        file["content_sha256"] = hashlib.sha256(raw).hexdigest()
        job = scan_snapshots(rulesets, [snapshot], [file], self.output)["jobs"][0]
        state = read_jsonl(self.output / job["file_status_path"])[0]
        self.assertEqual(state["status"], "source_error")
        self.assertIn("UnicodeDecodeError", state["error"])
        self.assertEqual(job["included_files"], 0)
        self.assertEqual(job["source_failed_files"], 1)

    def test_history_uses_only_latest_rules_and_skips_prebirth(self):
        self.rule()
        older = self.folder.parent / "3.12"
        older.mkdir()
        (older / "identifier.yml").write_text(
            (self.folder / "identifier.yml").read_text(), encoding="utf-8"
        )
        rulesets = discover_rulesets(self.rules_root)
        current, file_current = self.inventory()
        history, file_history = self.inventory(snapshot_id="history", kind="history")
        prebirth = {
            **history,
            "snapshot_id": "prebirth",
            "commit_sha": None,
            "status": "before_repository_history",
        }
        jobs = scan_snapshots(
            rulesets,
            [current, history, prebirth],
            [file_current, file_history],
            self.output,
        )["jobs"]
        self.assertEqual(len(jobs), 4)
        self.assertEqual(sum(job["status"] == "skipped" for job in jobs), 1)
        self.assertEqual(
            [job["python_version"] for job in jobs if job["snapshot_id"] == "history"],
            ["3.15"],
        )


if __name__ == "__main__":
    unittest.main()
