"""Strict, resumable occurrence mining over pinned source inventories.

Spans use one-based lines, zero-based Unicode columns, and half-open UTF-8
byte offsets. An occurrence pools exact same-span matches for an idiom;
different and nested spans remain separate. Form modernity comes from
explicit rule metadata. Source decoding is deliberately strict UTF-8:
non-UTF-8 files, including declared Latin-1, receive source_error status
and are excluded from comparable scan domains rather than normalized.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import yaml

from .common import hash_json, now_utc, read_json, version_key, write_json, write_jsonl

SCANNER_VERSION = "strict-occurrences-v2"


def _ast_grep():
    from ast_grep_py import SgRoot

    return SgRoot


def _model_id(run_id: str) -> str:
    return re.sub(r"-eval(?:-\d+)?$", "", run_id)


def _version(value) -> tuple[int, ...] | None:
    if not isinstance(value, str) or not re.fullmatch(r"\d+\.\d+", value):
        return None
    return tuple(map(int, value.split(".")))


def _form_status(meta: dict, snapshot: str) -> str:
    current, modern = _version(snapshot), _version(meta.get("modern_from"))
    legacy = _version(meta.get("legacy_from"))
    if current is None or modern is None:
        return "unknown"
    if meta.get("legacy_from") is not None and legacy is None:
        return "unknown"
    if legacy is not None and legacy < modern:
        return "unknown"
    if current < modern:
        return "not_yet_introduced"
    return "legacy" if legacy is not None and current >= legacy else "modern"


def _complexity(value) -> int:
    if isinstance(value, dict):
        return len(value) + sum(_complexity(v) for v in value.values())
    if isinstance(value, list):
        return sum(_complexity(v) for v in value)
    return 0


def _taxonomy(path: Path | None) -> dict:
    if path is None:
        return {}
    result = {}
    paths = sorted(path.glob("*.json")) if path.is_dir() else [path]
    for source in paths:
        document = read_json(source)
        rows = document if isinstance(document, list) else document.get("idioms", [])
        for row in rows:
            if "idiom_id" in row:
                result[row["idiom_id"]] = row
    return result


def discover_rulesets(
    rules_root: Path,
    runs: list[str] | None = None,
    versions: list[str] | None = None,
    taxonomy_path: Path | None = None,
) -> list[dict]:
    """Inventory every rule, including malformed or rejected rules.

    Coverage is all-valid at idiom granularity: one malformed constituent
    rule makes its idiom incomplete. Missing metadata is a ruleset-wide
    comparability problem because the affected target is unknown.
    """
    rules_root = Path(rules_root).resolve()
    if not rules_root.is_dir():
        raise ValueError(f"Rules directory does not exist: {rules_root}")
    run_dirs = {p.name: p for p in rules_root.iterdir() if p.is_dir()}
    requested = sorted(runs) if runs is not None else sorted(run_dirs)
    unknown = set(requested) - set(run_dirs)
    if unknown:
        raise ValueError(f"Requested rule runs not found: {sorted(unknown)}")
    taxonomy = _taxonomy(taxonomy_path)
    root = _ast_grep()("x = 1\n", "python").root()
    result = []
    for run in requested:
        available = {
            p.name: p
            for p in run_dirs[run].iterdir()
            if p.is_dir() and _version(p.name)
        }
        selected = sorted(
            versions if versions is not None else available, key=version_key
        )
        missing = set(selected) - set(available)
        if missing:
            raise ValueError(
                f"Requested rule versions not found for {run}: {sorted(missing)}"
            )
        for version in selected:
            folder = available[version]
            paths = sorted({*folder.glob("*.yml"), *folder.glob("*.yaml")})
            if not paths:
                raise ValueError(f"No YAML rules found: {folder}")
            rules = []
            for path in paths:
                raw = path.read_bytes()
                row = {
                    "rule_id": path.stem,
                    "idiom_id": None,
                    "pep": None,
                    "form_id": path.stem,
                    "source_path": str(path),
                    "source_sha256": hashlib.sha256(raw).hexdigest(),
                    "valid": False,
                    "error": None,
                    "config": None,
                    "config_digest": None,
                    "config_hash": None,
                    "metadata_digest": None,
                    "metadata_hash": None,
                    "modern_from": None,
                    "legacy_from": None,
                    "form_status_at_snapshot": "unknown",
                    "structural_complexity": 0,
                }
                try:
                    doc = yaml.safe_load(raw)
                    if not isinstance(doc, dict):
                        raise ValueError("Rule document must be a mapping")
                    meta = doc.get("metadata")
                    if not isinstance(meta, dict):
                        raise ValueError("Missing metadata mapping")
                    row["metadata_digest"] = hash_json(meta)
                    row["metadata_hash"] = row["metadata_digest"]
                    row["rule_id"] = doc.get("id") or path.stem
                    row["idiom_id"] = meta.get("idiom_id")
                    row["form_id"] = meta.get("form_id") or row["rule_id"]
                    if (
                        not isinstance(row["rule_id"], str)
                        or not row["rule_id"].strip()
                    ):
                        raise ValueError("Rule ID must be a nonempty string")
                    if (
                        not isinstance(row["idiom_id"], str)
                        or not row["idiom_id"].strip()
                    ):
                        raise ValueError("Missing metadata.idiom_id")
                    pep = meta.get("pep")
                    if isinstance(pep, bool) or not re.fullmatch(r"\d+", str(pep)):
                        raise ValueError("metadata.pep must be a positive integer")
                    row["pep"] = int(pep)
                    if row["pep"] <= 0:
                        raise ValueError("metadata.pep must be positive")
                    row["modern_from"] = meta.get("modern_from")
                    row["legacy_from"] = meta.get("legacy_from")
                    row["form_status_at_snapshot"] = _form_status(meta, version)
                    if taxonomy:
                        target = taxonomy.get(row["idiom_id"])
                        if target is None:
                            raise ValueError(
                                f"Unknown taxonomy idiom: {row['idiom_id']}"
                            )
                        if int(target["pep"]) != row["pep"]:
                            raise ValueError("Rule PEP does not match taxonomy")
                    if str(doc.get("language", "python")).lower() != "python":
                        raise ValueError("Only Python rules are supported")
                    config = {
                        key: doc[key]
                        for key in ("rule", "constraints", "utils")
                        if key in doc
                    }
                    row["config"] = config
                    row["config_digest"] = hash_json(config)
                    row["config_hash"] = row["config_digest"]
                    row["structural_complexity"] = _complexity(config)
                    if not isinstance(config.get("rule"), dict) or not config["rule"]:
                        raise ValueError("Missing nonempty rule mapping")
                    root.find_all(config)
                    row["valid"] = True
                except Exception as exc:
                    row["error"] = f"{type(exc).__name__}: {exc}"
                rules.append(row)
            counts = Counter(row["rule_id"] for row in rules)
            for row in rules:
                if counts[row["rule_id"]] > 1:
                    row["valid"] = False
                    row["error"] = "Duplicate rule ID within ruleset"
            idioms = {row["idiom_id"] for row in rules if row["idiom_id"]}
            failed = {
                row["idiom_id"] for row in rules if not row["valid"] and row["idiom_id"]
            }
            digest = hash_json(
                [(p.name, r["source_sha256"]) for p, r in zip(paths, rules)]
            )
            result.append(
                {
                    "ruleset_id": hash_json([run, version, digest])[:20],
                    "run_id": run,
                    "model_id": _model_id(run),
                    "python_version": version,
                    "digest": digest,
                    "config_digest": hash_json(
                        sorted((r["rule_id"], r["config_digest"]) for r in rules)
                    ),
                    "rules": rules,
                    "valid_rule_count": sum(r["valid"] for r in rules),
                    "invalid_rule_count": sum(not r["valid"] for r in rules),
                    "idiom_ids": sorted(idioms),
                    "failed_idioms": sorted(failed),
                    "valid_idioms": sorted(idioms - failed),
                    "has_unattributed_errors": any(
                        not r["valid"] and not r["idiom_id"] for r in rules
                    ),
                    "aggregation_policy": "presence_pooled_by_idiom; form statuses retained separately",
                }
            )
    return result


def _parse_errors(root) -> list[dict]:
    """Tree-sitter ERROR nodes and zero-width inserted recovery nodes."""
    errors, pending = [], [root]
    while pending:
        node = pending.pop()
        rng = node.range()
        if node.kind() == "ERROR" or (
            node.kind() != "module" and rng.start.index == rng.end.index
        ):
            errors.append(
                {
                    "kind": node.kind(),
                    "line": rng.start.line + 1,
                    "column": rng.start.column,
                }
            )
        pending.extend(node.children())
    return errors


def _source_sha(row: dict):
    return (
        row.get("content_sha256")
        or row.get("sha256")
        or row.get("source_sha256")
        or row.get("content_hash")
    )


def _repo(row: dict):
    return row.get("repo") or row.get("full_name")


def _scan_job(ruleset: dict, snapshot: dict, files: list[dict], folder: Path) -> dict:
    parser_version = importlib.metadata.version("ast-grep-py")
    inventory = sorted(
        (row["file_path"], _source_sha(row), str(row.get("source_path")))
        for row in files
    )
    inventory_digest = hash_json(inventory)
    fingerprint = hash_json(
        [SCANNER_VERSION, parser_version, ruleset["digest"], snapshot, inventory]
    )
    status_path = folder / "status.json"
    paths = {
        "occurrences": folder / "occurrences.jsonl",
        "file_status": folder / "file_status.jsonl",
        "rule_errors": folder / "rule_errors.jsonl",
    }
    if status_path.exists() and all(path.exists() for path in paths.values()):
        previous = read_json(status_path)
        if previous.get("fingerprint") == fingerprint:
            verified = all(
                hashlib.sha256(path.read_bytes()).hexdigest()
                == previous.get("artifact_sha256", {}).get(name)
                for name, path in paths.items()
            )
            # Re-read sources too: a content-addressed cache can be corrupted.
            try:
                verified = verified and all(
                    Path(row["source_path"]).is_file()
                    and hashlib.sha256(
                        Path(row["source_path"]).read_bytes()
                    ).hexdigest()
                    == _source_sha(row)
                    for row in files
                )
            except OSError:
                verified = False
            if verified:
                return {**previous, "resumed": True}
    start = time.monotonic()
    metadata = {
        key: ruleset[key]
        for key in ("ruleset_id", "run_id", "model_id", "python_version")
    }
    metadata.update(
        snapshot_id=snapshot["snapshot_id"],
        repo=_repo(snapshot),
        commit_sha=snapshot["commit_sha"],
    )
    errors = [
        {
            **metadata,
            "file_path": None,
            "rule_id": rule["rule_id"],
            "idiom_id": rule["idiom_id"],
            "phase": "preflight",
            "error": rule["error"],
        }
        for rule in ruleset["rules"]
        if not rule["valid"]
    ]
    valid_rules = [rule for rule in ruleset["rules"] if rule["valid"]]
    file_status, occurrences = [], []
    SgRoot = _ast_grep()
    for file in sorted(files, key=lambda row: row["file_path"]):
        path = file["file_path"]
        base = {**metadata, "file_path": path, "content_sha256": _source_sha(file)}
        state = {
            **base,
            "status": "ok",
            "failed_idioms": list(ruleset["failed_idioms"]),
            "error": None,
        }
        if ruleset["has_unattributed_errors"]:
            state["failed_idioms"] = list(ruleset["idiom_ids"])
        if state["failed_idioms"] or ruleset["has_unattributed_errors"]:
            state["status"] = "rule_error"
        try:
            raw = Path(file["source_path"]).read_bytes()
            expected = _source_sha(file)
            if not expected:
                raise ValueError("Inventory has no source SHA256")
            if hashlib.sha256(raw).hexdigest() != expected:
                raise ValueError("Source SHA256 differs from pinned inventory")
            source = raw.decode("utf-8")
            root = SgRoot(source, "python").root()
            recovery = _parse_errors(root)
            if recovery:
                state.update(
                    status="parse_error",
                    error=json.dumps(recovery),
                    failed_idioms=list(ruleset["idiom_ids"]),
                )
                file_status.append(state)
                continue
        except Exception as exc:
            state.update(
                status="source_error",
                error=f"{type(exc).__name__}: {exc}",
                failed_idioms=list(ruleset["idiom_ids"]),
            )
            file_status.append(state)
            continue
        by_span = {}
        byte_offsets = [0]
        for character in source:
            byte_offsets.append(byte_offsets[-1] + len(character.encode("utf-8")))
        for rule in valid_rules:
            try:
                hits = root.find_all(rule["config"])
                for node in hits:
                    rng = node.range()
                    key = (rule["idiom_id"], rng.start.index, rng.end.index)
                    if key not in by_span:
                        by_span[key] = {
                            **base,
                            "idiom_id": rule["idiom_id"],
                            "pep": rule["pep"],
                            "line_start": rng.start.line + 1,
                            "line_end": rng.end.line + 1,
                            "col_start": rng.start.column,
                            "col_end": rng.end.column,
                            "start_byte": byte_offsets[rng.start.index],
                            "end_byte": byte_offsets[rng.end.index],
                            "matched_sha256": hashlib.sha256(
                                node.text().encode("utf-8")
                            ).hexdigest(),
                            "rule_ids": [],
                            "form_statuses": [],
                            "forms": [],
                        }
                    occurrence = by_span[key]
                    occurrence["rule_ids"].append(rule["rule_id"])
                    occurrence["form_statuses"].append(rule["form_status_at_snapshot"])
                    occurrence["forms"].append(
                        {
                            "rule_id": rule["rule_id"],
                            "form_id": rule["form_id"],
                            "status": rule["form_status_at_snapshot"],
                            "modern_from": rule["modern_from"],
                            "legacy_from": rule["legacy_from"],
                        }
                    )
            except Exception as exc:
                state["status"] = "rule_error"
                state["failed_idioms"].append(rule["idiom_id"])
                errors.append(
                    {
                        **base,
                        "rule_id": rule["rule_id"],
                        "idiom_id": rule["idiom_id"],
                        "phase": "runtime",
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                )
        state["failed_idioms"] = sorted(set(state["failed_idioms"]))
        for occurrence in by_span.values():
            occurrence["rule_ids"] = sorted(set(occurrence["rule_ids"]))
            occurrence["form_statuses"] = sorted(set(occurrence["form_statuses"]))
            occurrence["target_complete"] = (
                occurrence["idiom_id"] not in state["failed_idioms"]
            )
        occurrences.extend(
            sorted(
                by_span.values(),
                key=lambda row: (row["start_byte"], row["end_byte"], row["idiom_id"]),
            )
        )
        file_status.append(state)
    folder.mkdir(parents=True, exist_ok=True)
    experiment_root = folder.parents[2]
    write_jsonl(paths["occurrences"], occurrences)
    write_jsonl(paths["file_status"], file_status)
    write_jsonl(paths["rule_errors"], errors)
    counts = Counter(row["status"] for row in file_status)
    status = {
        **metadata,
        "schema_version": 1,
        "snapshot_kind": snapshot.get("kind", snapshot.get("snapshot_kind", "current")),
        "scanner_version": SCANNER_VERSION,
        "parser_version": parser_version,
        "source_encoding_policy": "strict-utf8; non-UTF8 files are source_error",
        "span_policy": "one-based-lines; zero-based-Unicode-columns; half-open-UTF8-byte-offsets; exact-span-idiom-dedup",
        "fingerprint": fingerprint,
        "ruleset_digest": ruleset["digest"],
        "inventory_digest": inventory_digest,
        "created_at": now_utc(),
        "elapsed_seconds": round(time.monotonic() - start, 4),
        "file_count": len(files),
        "scanned_files": counts["ok"] + counts["rule_error"],
        "included_files": counts["ok"],
        "parse_failed_files": counts["parse_error"],
        "source_failed_files": counts["source_error"],
        "rule_failed_files": counts["rule_error"],
        "occurrence_count": len(occurrences),
        "rule_error_count": len(errors),
        "valid_idioms": ruleset["valid_idioms"],
        "failed_idioms": ruleset["failed_idioms"],
        "has_unattributed_errors": ruleset["has_unattributed_errors"],
        "status": (
            "complete"
            if not errors and counts["source_error"] == 0 and counts["parse_error"] == 0
            else "partial"
        ),
        "resumed": False,
        "paths": {
            name: str(path.relative_to(experiment_root)) for name, path in paths.items()
        },
        "occurrences_path": str(paths["occurrences"].relative_to(experiment_root)),
        "file_status_path": str(paths["file_status"].relative_to(experiment_root)),
        "rule_errors_path": str(paths["rule_errors"].relative_to(experiment_root)),
        "status_path": str(status_path.relative_to(experiment_root)),
        "artifact_sha256": {
            name: hashlib.sha256(path.read_bytes()).hexdigest()
            for name, path in paths.items()
        },
    }
    write_json(status_path, status)
    return status


def scan_snapshots(
    rulesets: list[dict],
    snapshots: list[dict],
    files: list[dict],
    output: Path,
    *,
    latest_version: str = "3.15",
) -> dict:
    """Scan all rule snapshots on current code; latest rules on historical code."""
    output = Path(output).resolve()
    by_snapshot = defaultdict(list)
    for row in files:
        source_path = Path(row["source_path"])
        if not source_path.is_absolute():
            source_path = output / source_path
        by_snapshot[row["snapshot_id"]].append(
            {**row, "source_path": str(source_path.resolve())}
        )
    snapshot_ids = {row["snapshot_id"] for row in snapshots}
    unknown = set(by_snapshot) - snapshot_ids
    if unknown:
        raise ValueError(f"Files reference unknown snapshots: {sorted(unknown)}")
    if len(snapshot_ids) != len(snapshots):
        raise ValueError("Duplicate snapshot IDs")
    for snapshot in snapshots:
        inventory = by_snapshot[snapshot["snapshot_id"]]
        if len({row["file_path"] for row in inventory}) != len(inventory):
            raise ValueError(
                f"Duplicate file paths in snapshot {snapshot['snapshot_id']}"
            )
        for row in inventory:
            if row.get("commit_sha") != snapshot.get("commit_sha") or _repo(
                row
            ) != _repo(snapshot):
                raise ValueError(
                    f"File inventory does not match pinned snapshot: {row['file_path']}"
                )
    jobs = []
    total = sum(
        not (
            snapshot.get("kind", snapshot.get("snapshot_kind", "current"))
            in {"historical", "history"}
            and ruleset["python_version"] != latest_version
        )
        for ruleset in rulesets
        for snapshot in snapshots
    )
    for ruleset in rulesets:
        for snapshot in snapshots:
            kind = snapshot.get("kind", snapshot.get("snapshot_kind", "current"))
            if (
                kind in {"historical", "history"}
                and ruleset["python_version"] != latest_version
            ):
                continue
            label = f"[scan {len(jobs) + 1}/{total}] {ruleset['run_id']}/{ruleset['python_version']} {_repo(snapshot)} {kind}"
            if snapshot.get("status", "ok") != "ok" or not snapshot.get("commit_sha"):
                jobs.append(
                    {
                        **{
                            key: ruleset[key]
                            for key in (
                                "ruleset_id",
                                "run_id",
                                "model_id",
                                "python_version",
                            )
                        },
                        "snapshot_id": snapshot["snapshot_id"],
                        "snapshot_kind": kind,
                        "repo": _repo(snapshot),
                        "commit_sha": snapshot.get("commit_sha"),
                        "status": "skipped",
                        "skip_reason": snapshot.get("status", "missing_commit"),
                        "file_count": 0,
                        "occurrence_count": None,
                    }
                )
                print(
                    f"{label}: skipped ({jobs[-1]['skip_reason']})",
                    file=sys.stderr,
                    flush=True,
                )
                continue
            folder = output / "jobs" / ruleset["ruleset_id"] / snapshot["snapshot_id"]
            print(
                f"{label} @{snapshot['commit_sha'][:12]}: {len(by_snapshot[snapshot['snapshot_id']])} files",
                file=sys.stderr,
                flush=True,
            )
            job = _scan_job(
                ruleset, snapshot, by_snapshot[snapshot["snapshot_id"]], folder
            )
            jobs.append(job)
            completion = "resumed" if job["resumed"] else job["status"]
            print(
                f"{label}: {completion}, {job['occurrence_count']} occurrences, {job['included_files']}/{job['file_count']} complete files, {job['parse_failed_files']} parse / {job['source_failed_files']} source / {job['rule_failed_files']} rule failures",
                file=sys.stderr,
                flush=True,
            )
    index = {
        "schema_version": 1,
        "scanner_version": SCANNER_VERSION,
        "created_at": now_utc(),
        "latest_version": latest_version,
        "jobs": jobs,
    }
    output.mkdir(parents=True, exist_ok=True)
    write_json(output / "rulesets.json", {"schema_version": 1, "rulesets": rulesets})
    write_json(output / "scan_index.json", index)
    return index
