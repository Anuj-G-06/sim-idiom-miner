"""Occurrence-based comparisons with explicit successful-scan denominators.

All CSVs are derived from immutable inventories and scan outputs. A detector
failure is never represented as a successful zero. No validation labels or LLM
requests are involved in this descriptive analysis.
"""

from __future__ import annotations

import math
import hashlib
import heapq
from bisect import bisect_right
from collections import Counter, defaultdict
from contextlib import closing
from datetime import date
from itertools import combinations, groupby
from pathlib import Path

from . import plots
from .common import (
    atomic_csv_writer,
    hash_json,
    now_utc,
    read_json,
    read_jsonl,
    version_key,
    write_csv,
    write_json,
)
from .occurrence_store import OccurrenceStore, build_occurrence_store


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def ratio(numerator: float, denominator: float) -> float | None:
    return numerator / denominator if denominator else None


def jaccard(left: set, right: set) -> float | None:
    """Empty/empty is unavailable, rather than evidence of agreement."""
    return ratio(len(left & right), len(left | right))


def _span(row: dict) -> tuple:
    if row.get("start_byte") is not None and row.get("end_byte") is not None:
        return ("bytes", int(row["start_byte"]), int(row["end_byte"]))
    return (
        "coordinates",
        int(row.get("line_start", 0)),
        int(row.get("col_start", 0)),
        int(row.get("line_end", 0)),
        int(row.get("col_end", 0)),
    )


def span_iou(left: dict, right: dict) -> float:
    """Byte intersection-over-union; coordinates are a fallback for old outputs."""
    if (
        left.get("file_path") != right.get("file_path")
        or left.get("snapshot_id") != right.get("snapshot_id")
        or left.get("idiom_id") != right.get("idiom_id")
    ):
        return 0.0
    a, b = _span(left), _span(right)
    if a[0] != b[0]:
        return 0.0
    if a[0] == "bytes":
        start_a, end_a, start_b, end_b = a[1], a[2], b[1], b[2]
    else:
        # New scans always supply bytes. This preserves a conservative fallback
        # for pre-existing artifacts; exact coordinates remain exact matches.
        if a == b:
            return 1.0
        if a[1] != a[3] or b[1] != b[3] or a[1] != b[1]:
            return 0.0
        start_a, end_a, start_b, end_b = a[2], a[4], b[2], b[4]
    if end_a <= start_a or end_b <= start_b:
        return float(a == b)
    intersection = max(0, min(end_a, end_b) - max(start_a, start_b))
    return intersection / (max(end_a, end_b) - min(start_a, start_b))


def deduplicate_occurrences(rows: list[dict]) -> list[dict]:
    """Merge exact target spans only; overlapping/nested constructs stay distinct."""
    unique = {}
    for row in rows:
        key = (
            row.get("snapshot_id"),
            row.get("file_path"),
            row.get("idiom_id"),
            _span(row),
        )
        if key not in unique:
            unique[key] = {
                **row,
                "rule_ids": list(row.get("rule_ids", [])),
                "form_statuses": list(row.get("form_statuses", [])),
            }
        else:
            for field in ("rule_ids", "form_statuses"):
                unique[key][field] = sorted(
                    set(unique[key][field]) | set(row.get(field, []))
                )
    return sorted(
        unique.values(),
        key=lambda row: (
            str(row.get("snapshot_id")),
            str(row.get("file_path")),
            str(row.get("idiom_id")),
            _span(row),
        ),
    )


def match_occurrences(
    left: list[dict], right: list[dict], threshold: float = 0.5
) -> tuple[list[tuple[int, int, float]], list[int], list[int]]:
    """Maximum-cardinality one-to-one matching, never transitive span union.

    Edges require the same snapshot, file, and idiom. Higher IoU edges are tried
    first for deterministic tie breaking; cardinality, not summed IoU, is the
    optimization objective.
    """
    if not 0 < threshold <= 1:
        raise ValueError("Overlap threshold must be greater than zero and at most one")
    groups, left_groups = defaultdict(list), defaultdict(list)
    for j, row in enumerate(right):
        groups[
            (row.get("snapshot_id"), row.get("file_path"), row.get("idiom_id"))
        ].append(j)
    for i, row in enumerate(left):
        left_groups[
            (row.get("snapshot_id"), row.get("file_path"), row.get("idiom_id"))
        ].append(i)
    edges = {i: [] for i in range(len(left))}

    def interval(row):
        value = _span(row)
        if value[0] == "bytes":
            return value[1], value[2]
        return value[1] * 1_000_000 + value[2], value[3] * 1_000_000 + value[4]

    for key, left_indices in left_groups.items():
        ordered_right = sorted(
            (interval(right[j])[0], interval(right[j])[1], j) for j in groups[key]
        )
        starts = [item[0] for item in ordered_right]
        pending, active, pointer = [], {}, 0
        for i in sorted(left_indices, key=lambda i: interval(left[i])):
            start, end = interval(left[i])
            while pointer < len(ordered_right) and ordered_right[pointer][0] <= start:
                rstart, rend, j = ordered_right[pointer]
                active[j] = (rstart, rend)
                heapq.heappush(pending, (rend, j))
                pointer += 1
            while pending and pending[0][0] < start:
                _, j = heapq.heappop(pending)
                active.pop(j, None)
            stop = bisect_right(starts, end)
            candidates = list(active) + [j for _, _, j in ordered_right[pointer:stop]]
            scored = [(j, span_iou(left[i], right[j])) for j in candidates]
            edges[i] = sorted(
                [(j, score) for j, score in scored if score >= threshold],
                key=lambda item: (-item[1], item[0]),
            )
    owner, assigned = {}, {}
    for initial in range(len(left)):
        queue, visited_left, parent_right, terminal = [initial], {initial}, {}, None
        position = 0
        while position < len(queue) and terminal is None:
            i = queue[position]
            position += 1
            for j, _ in edges[i]:
                if j in parent_right:
                    continue
                parent_right[j] = i
                if j not in owner:
                    terminal = j
                    break
                previous = owner[j]
                if previous not in visited_left:
                    queue.append(previous)
                    visited_left.add(previous)
        while terminal is not None:
            i = parent_right[terminal]
            old = assigned.get(i)
            owner[terminal], assigned[i] = i, terminal
            terminal = old
    pairs = sorted((i, j, span_iou(left[i], right[j])) for j, i in owner.items())
    matched_left = {i for i, _, _ in pairs}
    return (
        pairs,
        [i for i in range(len(left)) if i not in matched_left],
        [j for j in range(len(right)) if j not in owner],
    )


def _rank(values: list[float]) -> list[float]:
    positions = defaultdict(list)
    for index, value in enumerate(sorted(values)):
        positions[value].append(index + 1)
    return [sum(positions[value]) / len(positions[value]) for value in values]


def spearman(left: list[float], right: list[float]) -> float | None:
    if len(left) < 2 or len(left) != len(right):
        return None
    a, b = _rank(left), _rank(right)
    am, bm = sum(a) / len(a), sum(b) / len(b)
    denominator = math.sqrt(
        sum((v - am) ** 2 for v in a) * sum((v - bm) ** 2 for v in b)
    )
    return (
        sum((x - am) * (y - bm) for x, y in zip(a, b)) / denominator
        if denominator
        else None
    )


class _Data:
    def __init__(self, output: Path):
        self.output = output
        self.repos = self._jsonl("repos_selected.jsonl")
        self.snapshots = self._jsonl("snapshots.jsonl")
        self.snap_by_id = {row["snapshot_id"]: row for row in self.snapshots}
        self.files = self._jsonl("files.jsonl")
        self.files_by_snapshot = defaultdict(dict)
        for row in self.files:
            self.files_by_snapshot[row["snapshot_id"]][row["file_path"]] = row
        index = (
            read_json(output / "rulesets.json")
            if (output / "rulesets.json").exists()
            else []
        )
        self.rulesets = index.get("rulesets", []) if isinstance(index, dict) else index
        self.rs = {row["ruleset_id"]: row for row in self.rulesets}
        self.targets = {}
        self.all_targets = set()
        for ruleset in self.rulesets:
            by_idiom = defaultdict(list)
            for rule in ruleset.get("rules", []):
                if rule.get("idiom_id"):
                    by_idiom[rule["idiom_id"]].append(rule)
            self.targets[ruleset["ruleset_id"]] = {
                key
                for key, rules in by_idiom.items()
                if all(rule.get("valid", False) for rule in rules)
            }
            self.all_targets.update(by_idiom)
        self.jobs = {}
        self.status = {}
        self.file_status_counts = {}
        self._eligible_base = {}
        self._failed_files = {}
        index = (
            read_json(output / "scan_index.json")
            if (output / "scan_index.json").exists()
            else {}
        )
        print("[report] Verify scan metadata and file-status artifacts", flush=True)
        jobs = index.get("jobs", [])
        for position, job in enumerate(jobs, 1):
            if position % 100 == 0:
                print(f"[report] Verified metadata {position}/{len(jobs)}", flush=True)
            key = (job["ruleset_id"], job["snapshot_id"])
            if key in self.jobs:
                raise ValueError(f"Duplicate scan job in index: {key}")
            self.jobs[key] = job
            status_path = self.path(job.get("status_path"))
            self.status[key] = (
                read_json(status_path)
                if status_path and status_path.exists()
                else {"status": "missing_status"}
            )
            self._verify_job(job, self.status[key])
            file_path = self.path(job.get("file_status_path"))
            rows = read_jsonl(file_path) if file_path and file_path.exists() else []
            by_file = {row["file_path"]: row for row in rows}
            self.file_status_counts[key] = Counter(
                row.get("status", "unknown") for row in by_file.values()
            )
            base, failed = set(), defaultdict(set)
            inventory = self.files_by_snapshot.get(job["snapshot_id"], {})
            for row in by_file.values():
                file = row["file_path"]
                failures = row.get("failed_idioms", [])
                if file not in inventory or row.get("status") not in {
                    "ok",
                    "rule_error",
                    "partial",
                }:
                    continue
                if row.get("status") != "ok" and not failures:
                    continue
                base.add(file)
                for idiom in failures:
                    failed[idiom].add(file)
            self._eligible_base[key] = base
            self._failed_files[key] = failed
        self.current = self._unique_snapshots("current")
        self.history = self._unique_snapshots("history")
        self.store_manifest = build_occurrence_store(output)
        self.store = OccurrenceStore(self.store_manifest["database"])

    def close(self):
        self.store.close()

    def _verify_job(self, job: dict, status: dict) -> None:
        """Reject stale linked inputs and modified scan artifacts before aggregation."""
        if status.get("status") not in {"complete", "partial", "ok"}:
            return
        rid, sid = job["ruleset_id"], job["snapshot_id"]
        for field, expected in (("ruleset_id", rid), ("snapshot_id", sid)):
            if status.get(field) is not None and status[field] != expected:
                raise ValueError(f"Scan {field} mismatch: {rid}/{sid}")
        ruleset = self.rs.get(rid)
        if ruleset is None:
            raise ValueError(f"Unknown ruleset in scan index: {rid}")
        if status.get("ruleset_digest") != ruleset.get("digest"):
            raise ValueError(f"Stale scan ruleset digest: {rid}/{sid}")
        expected_snapshot = self.snap_by_id.get(sid)
        if expected_snapshot is None:
            raise ValueError(f"Unknown snapshot in scan index: {sid}")
        for field in ("repo", "commit_sha"):
            if status.get(field) is not None and status[field] != expected_snapshot.get(
                field
            ):
                raise ValueError(f"Stale scan {field}: {rid}/{sid}")
        rows = self.files_by_snapshot[sid]
        inventory = []
        for file in rows.values():
            sha = next(
                (
                    file[name]
                    for name in (
                        "content_sha256",
                        "sha256",
                        "source_sha256",
                        "content_hash",
                    )
                    if file.get(name)
                ),
                None,
            )
            path = self.path(file.get("source_path"))
            inventory.append(
                (file["file_path"], sha, str(path.resolve()) if path else None)
            )
        if hash_json(sorted(inventory)) != status.get("inventory_digest"):
            raise ValueError(f"Stale scan file inventory: {rid}/{sid}")
        hashes = status.get("artifact_sha256", {})
        if not {"occurrences", "file_status"} <= set(hashes):
            raise ValueError(f"Missing scan artifact hashes: {rid}/{sid}")
        index_hashes = job.get("artifact_sha256", {})
        if any(
            name in index_hashes and index_hashes[name] != expected
            for name, expected in hashes.items()
        ):
            raise ValueError(f"Scan index/status artifact hash mismatch: {rid}/{sid}")
        for name, expected in hashes.items():
            # The occurrence importer verifies this hash in its streaming pass.
            if name == "occurrences":
                continue
            path = self.path(
                job.get(f"{name}_path") or status.get("paths", {}).get(name)
            )
            if path is None or not path.exists() or _sha256_file(path) != expected:
                raise ValueError(f"Scan artifact hash mismatch: {rid}/{sid}/{name}")
        if status.get("fingerprint") is not None:
            fingerprint = hash_json(
                [
                    status.get("scanner_version"),
                    status.get("parser_version"),
                    ruleset["digest"],
                    expected_snapshot,
                    sorted(inventory),
                ]
            )
            if fingerprint != status["fingerprint"]:
                raise ValueError(f"Stale scan fingerprint: {rid}/{sid}")

    def path(self, value) -> Path | None:
        if not value:
            return None
        path = Path(value)
        return path if path.is_absolute() else self.output / path

    def _jsonl(self, name: str) -> list[dict]:
        path = self.output / name
        return read_jsonl(path) if path.exists() else []

    def _unique_snapshots(self, kind: str) -> list[dict]:
        seen, rows = set(), []
        for row in sorted(
            self.snapshots,
            key=lambda row: (row.get("snapshot_date", ""), row["snapshot_id"]),
        ):
            key = (row.get("repo"), row.get("commit_sha"))
            if (
                row.get("kind") != kind
                or row.get("status", "ok") != "ok"
                or not row.get("commit_sha")
                or key in seen
            ):
                continue
            seen.add(key)
            rows.append(row)
        return rows

    def eligible(self, ruleset_id: str, snapshot_id: str, idiom: str) -> set[str]:
        if idiom not in self.targets.get(ruleset_id, set()):
            return set()
        key = (ruleset_id, snapshot_id)
        # A completed or partial job may have some usable file-target pairs.
        if self.status.get(key, {}).get("status") not in {"complete", "partial", "ok"}:
            return set()
        base = self._eligible_base.get(key, set())
        failed = self._failed_files.get(key, {}).get(idiom)
        return base if not failed else base - failed

    def hits(
        self,
        ruleset_id: str,
        snapshot_id: str,
        idiom: str,
        domain: set[str] | None = None,
    ) -> list[dict]:
        if domain is None:
            domain = self.eligible(ruleset_id, snapshot_id, idiom)
        return list(self.iter_hits(ruleset_id, snapshot_id, idiom, domain))

    def iter_hits(self, ruleset_id, snapshot_id, idiom, domain=None):
        if domain is None:
            domain = self.eligible(ruleset_id, snapshot_id, idiom)
        return self.store.iter_hits(ruleset_id, snapshot_id, idiom, domain)

    def count_hits(self, ruleset_id, snapshot_id, idiom, domain=None):
        if domain is None:
            domain = self.eligible(ruleset_id, snapshot_id, idiom)
        return self.store.count_hits(ruleset_id, snapshot_id, idiom, domain)

    def hit_files(self, ruleset_id, snapshot_id, idiom, domain=None):
        if domain is None:
            domain = self.eligible(ruleset_id, snapshot_id, idiom)
        return self.store.hit_files(ruleset_id, snapshot_id, idiom, domain)

    def occurrence_count(self, ruleset_id, snapshot_id):
        return self.store.occurrence_count(ruleset_id, snapshot_id)

    def latest(self, version: str) -> list[dict]:
        return sorted(
            [row for row in self.rulesets if row.get("python_version") == version],
            key=lambda row: (row.get("run_id", ""), row["ruleset_id"]),
        )


def _grouped_hits(rows):
    for file_path, group in groupby(rows, key=lambda row: row["file_path"]):
        yield file_path, list(group)


def _merge_hit_groups(left, right):
    """Merge ordered hit streams while retaining only one file in memory."""
    left_groups, right_groups = iter(_grouped_hits(left)), iter(_grouped_hits(right))
    a = next(left_groups, None)
    b = next(right_groups, None)
    while a is not None or b is not None:
        if b is None or (a is not None and a[0] < b[0]):
            yield a[0], a[1], []
            a = next(left_groups, None)
        elif a is None or b[0] < a[0]:
            yield b[0], [], b[1]
            b = next(right_groups, None)
        else:
            yield a[0], a[1], b[1]
            a = next(left_groups, None)
            b = next(right_groups, None)


def _comparison(
    data: _Data,
    a: dict,
    b: dict,
    snapshots: list[dict],
    idiom: str,
    threshold: float,
    audit_emit=None,
) -> dict:
    domain_count = sloc = 0
    occurrences_a = occurrences_b = 0
    exact_shared = exact_union = 0
    overlap_shared = overlap_only_a = overlap_only_b = 0
    hit_files_a = hit_files_b = hit_files_shared = hit_files_union = 0
    aid, bid = a["ruleset_id"], b["ruleset_id"]
    supported = idiom in data.targets.get(aid, set()) and idiom in data.targets.get(
        bid, set()
    )
    for snapshot in snapshots:
        sid = snapshot["snapshot_id"]
        common = data.eligible(aid, sid, idiom) & data.eligible(bid, sid, idiom)
        domain_count += len(common)
        sloc += sum(
            data.files_by_snapshot[sid][file].get("sloc", 0) or 0 for file in common
        )
        left = data.iter_hits(aid, sid, idiom, common)
        right = data.iter_hits(bid, sid, idiom, common)
        for _, left_rows, right_rows in _merge_hit_groups(left, right):
            occurrences_a += len(left_rows)
            occurrences_b += len(right_rows)
            left_keys = {_span(row) for row in left_rows}
            right_keys = {_span(row) for row in right_rows}
            exact_shared += len(left_keys & right_keys)
            exact_union += len(left_keys | right_keys)
            hit_files_a += bool(left_rows)
            hit_files_b += bool(right_rows)
            hit_files_shared += bool(left_rows and right_rows)
            hit_files_union += bool(left_rows or right_rows)
            pairs, only_a, only_b = match_occurrences(left_rows, right_rows, threshold)
            overlap_shared += len(pairs)
            overlap_only_a += len(only_a)
            overlap_only_b += len(only_b)
            if audit_emit is not None:
                comparison = {
                    "run_a": a.get("run_id"),
                    "run_b": b.get("run_id"),
                    "ruleset_a": aid,
                    "ruleset_b": bid,
                    "idiom_id": idiom,
                }
                for i, j, score in pairs:
                    audit_emit(
                        _audit_row(
                            comparison,
                            left_rows[i],
                            right_rows[j],
                            "matched",
                            score,
                        )
                    )
                for i in only_a:
                    audit_emit(
                        _audit_row(comparison, left_rows[i], None, "only_a", None)
                    )
                for j in only_b:
                    audit_emit(
                        _audit_row(comparison, None, right_rows[j], "only_b", None)
                    )
    row = {
        "run_a": a.get("run_id"),
        "run_b": b.get("run_id"),
        "model_a": a.get("model_id"),
        "model_b": b.get("model_id"),
        "ruleset_a": aid,
        "ruleset_b": bid,
        "python_a": a.get("python_version"),
        "python_b": b.get("python_version"),
        "idiom_id": idiom,
        "status": (
            "ok"
            if domain_count
            else (
                "no_common_successful_files"
                if supported
                else "missing_or_invalid_detector"
            )
        ),
        "common_files": domain_count,
        "common_sloc": sloc,
        "occurrences_a": occurrences_a,
        "occurrences_b": occurrences_b,
        "exact_shared": exact_shared,
        "exact_union": exact_union,
        "exact_jaccard": ratio(exact_shared, exact_union) if domain_count else None,
        "overlap_shared": overlap_shared,
        "overlap_jaccard": (
            ratio(overlap_shared, occurrences_a + occurrences_b - overlap_shared)
            if domain_count
            else None
        ),
        "overlap_only_a": overlap_only_a,
        "overlap_only_b": overlap_only_b,
        "overlap_threshold": threshold,
        "file_jaccard": (
            ratio(hit_files_shared, hit_files_union) if domain_count else None
        ),
    }
    return row


def _audit_row(
    comparison: dict,
    left: dict | None,
    right: dict | None,
    status: str,
    iou: float | None,
) -> dict:
    value = left or right
    row = {
        key: comparison[key]
        for key in ("run_a", "run_b", "ruleset_a", "ruleset_b", "idiom_id")
    }
    row.update(
        {
            "snapshot_id": value.get("snapshot_id"),
            "repo": value.get("repo"),
            "commit_sha": value.get("commit_sha"),
            "file_path": value.get("file_path"),
            "match_status": status,
            "iou": iou,
        }
    )
    for prefix, occurrence in (("a", left), ("b", right)):
        for field in (
            "line_start",
            "col_start",
            "line_end",
            "col_end",
            "start_byte",
            "end_byte",
            "matched_sha256",
            "rule_ids",
            "form_statuses",
        ):
            row[f"{prefix}_{field}"] = occurrence.get(field) if occurrence else None
    return row


_AGREEMENT_FIELDS = [
    "run_a",
    "run_b",
    "model_a",
    "model_b",
    "ruleset_a",
    "ruleset_b",
    "python_a",
    "python_b",
    "idiom_id",
    "status",
    "common_files",
    "common_sloc",
    "occurrences_a",
    "occurrences_b",
    "exact_shared",
    "exact_union",
    "exact_jaccard",
    "overlap_shared",
    "overlap_jaccard",
    "overlap_only_a",
    "overlap_only_b",
    "overlap_threshold",
    "file_jaccard",
]
_AUDIT_FIELDS = [
    "run_a",
    "run_b",
    "ruleset_a",
    "ruleset_b",
    "idiom_id",
    "snapshot_id",
    "repo",
    "commit_sha",
    "file_path",
    "match_status",
    "iou",
] + [
    f"{prefix}_{field}"
    for prefix in ("a", "b")
    for field in (
        "line_start",
        "col_start",
        "line_end",
        "col_end",
        "start_byte",
        "end_byte",
        "matched_sha256",
        "rule_ids",
        "form_statuses",
    )
]


def _mean(values) -> float | None:
    values = [value for value in values if value is not None]
    return sum(values) / len(values) if values else None


def _collect_agreement(
    data: _Data, latest: list[dict], threshold: float, audit_emit=None
) -> list[dict]:
    rows = []
    for a, b in combinations(latest, 2):
        print(f"[report] Compare {a.get('run_id')} / {b.get('run_id')}", flush=True)
        idioms = sorted(
            data.targets.get(a["ruleset_id"], set())
            | data.targets.get(b["ruleset_id"], set())
            | {
                r.get("idiom_id")
                for rs in (a, b)
                for r in rs.get("rules", [])
                if r.get("idiom_id")
            }
        )
        for position, idiom in enumerate(idioms, 1):
            if position == 1 or position % 10 == 0:
                print(f"[report]   Idiom {position}/{len(idioms)}: {idiom}", flush=True)
            rows.append(
                _comparison(
                    data,
                    a,
                    b,
                    data.current,
                    idiom,
                    threshold,
                    audit_emit=audit_emit,
                )
            )
    return rows


def _model_reports(
    data: _Data, destination: Path, latest: list[dict], threshold: float
) -> list[dict]:
    print("[report] Model agreement and occurrence audit", flush=True)
    with atomic_csv_writer(
        destination / "occurrence_disagreements.csv", _AUDIT_FIELDS
    ) as emit:
        rows = _collect_agreement(data, latest, threshold, audit_emit=emit)
    write_csv(destination / "model_agreement.csv", rows, _AGREEMENT_FIELDS)
    summaries = []
    for a, b in combinations(latest, 2):
        selected = [
            row
            for row in rows
            if row["ruleset_a"] == a["ruleset_id"]
            and row["ruleset_b"] == b["ruleset_id"]
        ]
        summaries.append(
            {
                "run_a": a.get("run_id"),
                "run_b": b.get("run_id"),
                "idioms_with_common_coverage": sum(
                    row["common_files"] > 0 for row in selected
                ),
                "idioms_with_nonempty_union": sum(
                    row["exact_union"] > 0 for row in selected
                ),
                "macro_exact_jaccard": _mean(row["exact_jaccard"] for row in selected),
                "macro_overlap_jaccard": _mean(
                    row["overlap_jaccard"] for row in selected
                ),
                "micro_exact_jaccard": ratio(
                    sum(row["exact_shared"] for row in selected),
                    sum(row["exact_union"] for row in selected),
                ),
                "micro_overlap_jaccard": ratio(
                    sum(row["overlap_shared"] for row in selected),
                    sum(
                        row["occurrences_a"]
                        + row["occurrences_b"]
                        - row["overlap_shared"]
                        for row in selected
                    ),
                ),
            }
        )
    write_csv(
        destination / "model_agreement_summary.csv",
        summaries,
        [
            "run_a",
            "run_b",
            "idioms_with_common_coverage",
            "idioms_with_nonempty_union",
            "macro_exact_jaccard",
            "macro_overlap_jaccard",
            "micro_exact_jaccard",
            "micro_overlap_jaccard",
        ],
    )
    labels = sorted({rs.get("run_id", rs["ruleset_id"]) for rs in latest})
    for metric in ("macro_exact_jaccard", "macro_overlap_jaccard"):
        matrix = {}
        for row in summaries:
            matrix[(row["run_a"], row["run_b"])] = row[metric]
            matrix[(row["run_b"], row["run_a"])] = row[metric]
        plots.heatmap(
            destination / f"{metric}.svg",
            metric.replace("_", " "),
            labels,
            labels,
            matrix,
            note="Same current commits; only common successful file-target domains. Empty unions excluded.",
        )
    plots.bars(
        destination / "disagreement_by_idiom.svg",
        "Mean cross-run occurrence disagreement by idiom",
        [
            (
                idiom,
                _mean(
                    (
                        1 - row["overlap_jaccard"]
                        if row["overlap_jaccard"] is not None
                        else None
                    )
                    for row in rows
                    if row["idiom_id"] == idiom
                ),
            )
            for idiom in sorted({r["idiom_id"] for r in rows})
        ],
        note="One-to-one byte-span IoU matching; complete counts in model_agreement.csv.",
    )
    _unique_detections(data, destination, latest)
    return rows


def _unique_detections(data: _Data, destination: Path, latest: list[dict]) -> None:
    summaries = []
    membership_fields = [
        "idiom_id",
        "snapshot_id",
        "repo",
        "file_path",
        "span",
        "ruleset_ids",
        "run_ids",
        "runs_detecting",
        "runs_compared",
    ]
    print("[report] Cross-model exact-span membership", flush=True)
    with atomic_csv_writer(
        destination / "cross_model_occurrence_membership.csv", membership_fields
    ) as emit:
        for position, idiom in enumerate(sorted(data.all_targets), 1):
            if position == 1 or position % 10 == 0:
                print(
                    f"[report]   Membership {position}/{len(data.all_targets)}: {idiom}",
                    flush=True,
                )
            common_targets = len(latest) >= 2 and all(
                idiom in data.targets[rs["ruleset_id"]] for rs in latest
            )
            common_files = 0
            counts = {
                rs["ruleset_id"]: Counter(exact=0, exclusive=0, shared=0, all_runs=0)
                for rs in latest
            }
            if common_targets:
                for snapshot in data.current:
                    sid = snapshot["snapshot_id"]
                    domain = set.intersection(
                        *(data.eligible(rs["ruleset_id"], sid, idiom) for rs in latest)
                    )
                    common_files += len(domain)
                    grouped = {
                        rs["ruleset_id"]: iter(
                            _grouped_hits(
                                data.iter_hits(rs["ruleset_id"], sid, idiom, domain)
                            )
                        )
                        for rs in latest
                    }
                    heads = {rid: next(rows, None) for rid, rows in grouped.items()}
                    while any(value is not None for value in heads.values()):
                        file_path = min(
                            value[0] for value in heads.values() if value is not None
                        )
                        identities = defaultdict(set)
                        for rid, value in list(heads.items()):
                            if value is None or value[0] != file_path:
                                continue
                            for row in value[1]:
                                identities[_span(row)].add(rid)
                            heads[rid] = next(grouped[rid], None)
                        for span, members in sorted(identities.items()):
                            emit(
                                {
                                    "idiom_id": idiom,
                                    "snapshot_id": sid,
                                    "repo": snapshot["repo"],
                                    "file_path": file_path,
                                    "span": span,
                                    "ruleset_ids": sorted(members),
                                    "run_ids": sorted(
                                        data.rs[rid].get("run_id", rid)
                                        for rid in members
                                    ),
                                    "runs_detecting": len(members),
                                    "runs_compared": len(latest),
                                }
                            )
                            for rid in members:
                                counts[rid]["exact"] += 1
                                counts[rid][
                                    "exclusive" if len(members) == 1 else "shared"
                                ] += 1
                                if len(members) == len(latest):
                                    counts[rid]["all_runs"] += 1
            for rs in latest:
                rid = rs["ruleset_id"]
                summaries.append(
                    {
                        "run_id": rs.get("run_id"),
                        "idiom_id": idiom,
                        "status": (
                            "ok"
                            if common_files
                            else (
                                "no_common_successful_files"
                                if common_targets
                                else "insufficient_common_detector_coverage"
                            )
                        ),
                        "runs_compared": len(latest),
                        "common_files": common_files,
                        "exact_occurrences": (
                            counts[rid]["exact"] if common_files else None
                        ),
                        "exclusive_occurrences": (
                            counts[rid]["exclusive"] if common_files else None
                        ),
                        "shared_occurrences": (
                            counts[rid]["shared"] if common_files else None
                        ),
                        "all_run_occurrences": (
                            counts[rid]["all_runs"] if common_files else None
                        ),
                    }
                )
    write_csv(
        destination / "model_unique_detections.csv",
        summaries,
        [
            "run_id",
            "idiom_id",
            "status",
            "runs_compared",
            "common_files",
            "exact_occurrences",
            "exclusive_occurrences",
            "shared_occurrences",
            "all_run_occurrences",
        ],
    )
    plots.bars(
        destination / "unique_detections.svg",
        "Exact-span occurrences exclusive to one run",
        [
            (f'{row["run_id"]} / {row["idiom_id"]}', row["exclusive_occurrences"])
            for row in summaries
        ],
        note="Common successful domain across all runs; differing span boundaries can appear exclusive. See IoU comparison separately.",
    )


def _taxonomy(path: Path | None) -> dict:
    if path is None:
        return {}
    paths = sorted(path.glob("*.json")) if path.is_dir() else [path]
    result = {}
    for source in paths:
        value = read_json(source)
        rows = value if isinstance(value, list) else value.get("idioms", [])
        for row in rows:
            if row.get("idiom_id"):
                result[row["idiom_id"]] = row
    return result


def _version_transition(
    data: _Data,
    run: str,
    earlier: dict,
    later: dict,
    threshold: float,
    changes: list[dict],
    transitions: list[dict],
    audit_emit,
) -> None:
    print(
        f"[report] {run}: {earlier['python_version']} → {later['python_version']}",
        flush=True,
    )
    before = {row["rule_id"]: row for row in earlier.get("rules", [])}
    after = {row["rule_id"]: row for row in later.get("rules", [])}
    for rule_id in sorted(set(before) | set(after)):
        old, new = before.get(rule_id), after.get(rule_id)
        event = (
            "added"
            if old is None
            else (
                "removed"
                if new is None
                else (
                    "body_changed"
                    if old.get("config_hash") != new.get("config_hash")
                    else (
                        "metadata_changed"
                        if old.get("metadata_hash") != new.get("metadata_hash")
                        else "unchanged"
                    )
                )
            )
        )
        changes.append(
            {
                "run_id": run,
                "python_from": earlier["python_version"],
                "python_to": later["python_version"],
                "rule_id": rule_id,
                "idiom_id": (new or old).get("idiom_id"),
                "event": event,
                "valid_before": old.get("valid") if old else None,
                "valid_after": new.get("valid") if new else None,
                "config_hash_before": old.get("config_hash") if old else None,
                "config_hash_after": new.get("config_hash") if new else None,
            }
        )
    old_targets, new_targets = (
        data.targets[earlier["ruleset_id"]],
        data.targets[later["ruleset_id"]],
    )
    for idiom in sorted(old_targets | new_targets):
        row = _comparison(
            data,
            earlier,
            later,
            data.current,
            idiom,
            threshold,
            audit_emit=audit_emit,
        )
        row["coverage_change"] = (
            "retained"
            if idiom in old_targets & new_targets
            else ("added_detector" if idiom in new_targets else "removed_detector")
        )
        # Occurrence change is interpretable only for common valid targets.
        row["retained_occurrences"] = (
            row["overlap_shared"] if row["coverage_change"] == "retained" else None
        )
        row["gained_occurrences"] = (
            row["overlap_only_b"] if row["coverage_change"] == "retained" else None
        )
        row["lost_occurrences"] = (
            row["overlap_only_a"] if row["coverage_change"] == "retained" else None
        )
        transitions.append(row)


def _version_reports(
    data: _Data,
    destination: Path,
    threshold: float,
    agreement: list[dict],
    taxonomy: dict,
    generation_logs: Path | None,
) -> None:
    registry, changes, transitions, complexity = [], [], [], []
    by_run = defaultdict(list)
    for ruleset in data.rulesets:
        by_run[ruleset.get("run_id", ruleset.get("model_id"))].append(ruleset)
        rules = ruleset.get("rules", [])
        registry.append(
            {
                "run_id": ruleset.get("run_id"),
                "model_id": ruleset.get("model_id"),
                "python_version": ruleset.get("python_version"),
                "ruleset_id": ruleset["ruleset_id"],
                "rules": len(rules),
                "valid_rules": sum(bool(row.get("valid")) for row in rules),
                "invalid_rules": sum(not row.get("valid", False) for row in rules),
                "idioms": len(
                    {row.get("idiom_id") for row in rules if row.get("idiom_id")}
                ),
                "fully_valid_idioms": len(data.targets[ruleset["ruleset_id"]]),
                "peps": len(
                    {str(row.get("pep")) for row in rules if row.get("pep") is not None}
                ),
                "fully_valid_peps": len(
                    {
                        str(row.get("pep"))
                        for row in rules
                        if row.get("pep") is not None
                        and row.get("idiom_id") in data.targets[ruleset["ruleset_id"]]
                    }
                ),
                "structural_complexity_total": sum(
                    row.get("structural_complexity", 0) or 0 for row in rules
                ),
            }
        )
        for idiom in sorted(
            {rule.get("idiom_id") for rule in rules if rule.get("idiom_id")}
        ):
            selected = [rule for rule in rules if rule.get("idiom_id") == idiom]
            introduced = taxonomy.get(idiom, {}).get("introduced_in")
            age = (
                version_key(ruleset["python_version"])[1] - version_key(introduced)[1]
                if introduced
                and version_key(ruleset["python_version"])[0]
                == version_key(introduced)[0]
                else None
            )
            complexity.append(
                {
                    "run_id": ruleset.get("run_id"),
                    "python_version": ruleset["python_version"],
                    "idiom_id": idiom,
                    "introduced_in": introduced,
                    "age_in_minor_releases": age,
                    "rules": len(selected),
                    "valid_rules": sum(bool(rule.get("valid")) for rule in selected),
                    "invalid_rules": sum(
                        not rule.get("valid", False) for rule in selected
                    ),
                    "fully_valid_target": idiom in data.targets[ruleset["ruleset_id"]],
                    "structural_complexity_total": sum(
                        rule.get("structural_complexity", 0) or 0 for rule in selected
                    ),
                    "structural_complexity_max": max(
                        (
                            rule.get("structural_complexity", 0) or 0
                            for rule in selected
                        ),
                        default=0,
                    ),
                    "form_statuses": sorted(
                        {
                            str(rule.get("form_status_at_snapshot", "unknown"))
                            for rule in selected
                        }
                    ),
                }
            )
    print("[report] Rule-version evolution and occurrence audit", flush=True)
    with atomic_csv_writer(
        destination / "occurrence_change_audit.csv", _AUDIT_FIELDS
    ) as emit:
        for run, snapshots in by_run.items():
            snapshots.sort(key=lambda rs: version_key(rs["python_version"]))
            for earlier, later in zip(snapshots, snapshots[1:]):
                _version_transition(
                    data,
                    run,
                    earlier,
                    later,
                    threshold,
                    changes,
                    transitions,
                    emit,
                )
    write_csv(
        destination / "registry_growth.csv",
        registry,
        [
            "run_id",
            "model_id",
            "python_version",
            "ruleset_id",
            "rules",
            "valid_rules",
            "invalid_rules",
            "idioms",
            "fully_valid_idioms",
            "peps",
            "fully_valid_peps",
            "structural_complexity_total",
        ],
    )
    write_csv(
        destination / "idiom_rule_complexity.csv",
        complexity,
        [
            "run_id",
            "python_version",
            "idiom_id",
            "introduced_in",
            "age_in_minor_releases",
            "rules",
            "valid_rules",
            "invalid_rules",
            "fully_valid_target",
            "structural_complexity_total",
            "structural_complexity_max",
            "form_statuses",
        ],
    )
    write_csv(
        destination / "rule_changes.csv",
        changes,
        [
            "run_id",
            "python_from",
            "python_to",
            "rule_id",
            "idiom_id",
            "event",
            "valid_before",
            "valid_after",
            "config_hash_before",
            "config_hash_after",
        ],
    )
    write_csv(
        destination / "occurrence_changes.csv",
        transitions,
        _AGREEMENT_FIELDS
        + [
            "coverage_change",
            "retained_occurrences",
            "gained_occurrences",
            "lost_occurrences",
        ],
    )
    series = {
        run: [
            (rs["python_version"], float(len(data.targets[rs["ruleset_id"]])))
            for rs in sorted(
                snapshots, key=lambda rs: version_key(rs["python_version"])
            )
        ]
        for run, snapshots in by_run.items()
    }
    plots.lines(
        destination / "registry_growth.svg",
        "Fully valid idiom coverage across rule snapshots",
        series,
        note="Rule counts and invalid/missing detectors are recorded separately.",
    )
    xlabels = sorted(
        {
            f'{row["run_a"]}: {row["python_a"]} → {row["python_b"]}'
            for row in transitions
        }
    )
    ylabels = sorted({row["idiom_id"] for row in transitions})
    matrix = {
        (f'{row["run_a"]}: {row["python_a"]} → {row["python_b"]}', row["idiom_id"]): (
            (row["gained_occurrences"] or 0) + (row["lost_occurrences"] or 0)
            if row["common_files"]
            else None
        )
        for row in transitions
    }
    plots.heatmap(
        destination / "occurrence_changes.svg",
        "Changed occurrences on fixed repository code",
        xlabels,
        ylabels,
        matrix,
        note="Gained + lost occurrences; one-to-one overlap matching. Changes are not automatically errors.",
    )
    ages = []
    for row in agreement:
        introduced = taxonomy.get(row["idiom_id"], {}).get("introduced_in")
        age = None
        if introduced and row.get("python_a"):
            current, initial = version_key(row["python_a"]), version_key(introduced)
            if current[0] == initial[0]:
                age = current[1] - initial[1]
        ages.append(
            {
                "run_a": row["run_a"],
                "run_b": row["run_b"],
                "idiom_id": row["idiom_id"],
                "introduced_in": introduced,
                "age_in_minor_releases": age,
                "overlap_jaccard": row["overlap_jaccard"],
                "occurrences_a": row["occurrences_a"],
                "occurrences_b": row["occurrences_b"],
                "common_files": row["common_files"],
            }
        )
    write_csv(
        destination / "agreement_by_idiom_age.csv",
        ages,
        [
            "run_a",
            "run_b",
            "idiom_id",
            "introduced_in",
            "age_in_minor_releases",
            "overlap_jaccard",
            "occurrences_a",
            "occurrences_b",
            "common_files",
        ],
    )
    age_series = {
        "mean overlap agreement": [
            (
                str(age).zfill(3),
                _mean(
                    row["overlap_jaccard"]
                    for row in ages
                    if row["age_in_minor_releases"] == age
                ),
            )
            for age in sorted(
                {
                    row["age_in_minor_releases"]
                    for row in ages
                    if row["age_in_minor_releases"] is not None
                }
            )
        ]
    }
    plots.lines(
        destination / "agreement_by_idiom_age.svg",
        "Cross-run agreement by idiom age",
        age_series,
        note="Age in minor releases; observational comparison, with sample sizes in CSV.",
    )
    effort = []
    if generation_logs and generation_logs.exists():
        paths = (
            [generation_logs]
            if generation_logs.is_file()
            else sorted(generation_logs.rglob("*.jsonl"))
        )
        for path in paths:
            rows = read_jsonl(path)
            for index, row in enumerate(rows):
                effort.append(
                    {
                        "source_path": str(path),
                        "event_index": index,
                        "run_id": row.get("run_id"),
                        "python_version": row.get("python_version"),
                        "event": row.get("event", row.get("type")),
                        "status": row.get("status"),
                        "raw_event": row,
                    }
                )
    write_csv(
        destination / "generation_effort.csv",
        effort,
        [
            "source_path",
            "event_index",
            "run_id",
            "python_version",
            "event",
            "status",
            "raw_event",
        ],
    )
    write_json(
        destination / "generation_effort_status.json",
        {
            "status": "raw_events_available" if effort else "unavailable",
            "note": "Generation effort cannot be inferred from final YAML. Raw supplied events are exported without assuming a provider-specific log schema.",
            "events": len(effort),
        },
    )


def _repo_metadata(data: _Data) -> dict:
    return {row.get("full_name", row.get("repo")): row for row in data.repos}


def _repository_reports(
    data: _Data, destination: Path, latest: list[dict]
) -> list[dict]:
    metadata = _repo_metadata(data)
    rows = []
    for ruleset in latest:
        rid = ruleset["ruleset_id"]
        for snapshot in data.current:
            sid, repo = snapshot["snapshot_id"], snapshot["repo"]
            inventory = data.files_by_snapshot[sid]
            for idiom in sorted(data.all_targets):
                domain = data.eligible(rid, sid, idiom)
                matched = data.hit_files(rid, sid, idiom, domain)
                occurrence_count = data.count_hits(rid, sid, idiom, domain)
                sloc = sum(inventory[file].get("sloc", 0) or 0 for file in domain)
                repo_meta = metadata.get(repo, {})
                rows.append(
                    {
                        "run_id": ruleset.get("run_id"),
                        "model_id": ruleset.get("model_id"),
                        "ruleset_id": rid,
                        "python_version": ruleset.get("python_version"),
                        "repo": repo,
                        "snapshot_id": sid,
                        "commit_sha": snapshot["commit_sha"],
                        "idiom_id": idiom,
                        "status": (
                            "ok"
                            if domain
                            else (
                                "no_successful_files"
                                if idiom in data.targets[rid]
                                else "missing_or_invalid_detector"
                            )
                        ),
                        "inventory_files": len(inventory),
                        "eligible_files": len(domain),
                        "eligible_sloc": sloc,
                        "matched_files": len(matched) if domain else None,
                        "occurrences": occurrence_count if domain else None,
                        "file_prevalence": ratio(len(matched), len(domain)),
                        "occurrences_per_kloc": (
                            ratio(1000 * occurrence_count, sloc) if domain else None
                        ),
                        "python_floor": snapshot.get("python_floor") or "unknown",
                        "star_stratum": repo_meta.get(
                            "star_stratum",
                            repo_meta.get(
                                "stars_stratum", repo_meta.get("star_band", "unknown")
                            ),
                        ),
                        "domain": repo_meta.get(
                            "domain", repo_meta.get("manual_domain", "unknown")
                        )
                        or "unknown",
                    }
                )
    fields = [
        "run_id",
        "model_id",
        "ruleset_id",
        "python_version",
        "repo",
        "snapshot_id",
        "commit_sha",
        "idiom_id",
        "status",
        "inventory_files",
        "eligible_files",
        "eligible_sloc",
        "matched_files",
        "occurrences",
        "file_prevalence",
        "occurrences_per_kloc",
        "python_floor",
        "star_stratum",
        "domain",
    ]
    write_csv(destination / "repo_idiom_prevalence.csv", rows, fields)
    spread, groups = [], []
    for ruleset in latest:
        for idiom in sorted(data.all_targets):
            cells = [
                row
                for row in rows
                if row["ruleset_id"] == ruleset["ruleset_id"]
                and row["idiom_id"] == idiom
                and row["eligible_files"]
            ]
            counts = [row["occurrences"] for row in cells]
            total = sum(counts)
            spread.append(
                {
                    "run_id": ruleset.get("run_id"),
                    "ruleset_id": ruleset["ruleset_id"],
                    "idiom_id": idiom,
                    "eligible_repositories": len(cells),
                    "repositories_with_detection": sum(
                        row["occurrences"] > 0 for row in cells
                    ),
                    "repo_prevalence": ratio(
                        sum(row["occurrences"] > 0 for row in cells), len(cells)
                    ),
                    "occurrences": total if cells else None,
                    "pooled_file_prevalence": ratio(
                        sum(row["matched_files"] for row in cells),
                        sum(row["eligible_files"] for row in cells),
                    ),
                    "mean_repo_file_prevalence": _mean(
                        row["file_prevalence"] for row in cells
                    ),
                    "pooled_occurrences_per_kloc": ratio(
                        1000 * total, sum(row["eligible_sloc"] for row in cells)
                    ),
                    "mean_repo_occurrences_per_kloc": _mean(
                        row["occurrences_per_kloc"] for row in cells
                    ),
                    "top_repo_occurrence_share": ratio(max(counts, default=0), total),
                    "concentration_hhi": (
                        sum((count / total) ** 2 for count in counts) if total else None
                    ),
                }
            )
            for dimension in ("python_floor", "star_stratum", "domain"):
                for value in sorted({str(row[dimension]) for row in cells}):
                    subset = [row for row in cells if str(row[dimension]) == value]
                    groups.append(
                        {
                            "run_id": ruleset.get("run_id"),
                            "idiom_id": idiom,
                            "dimension": dimension,
                            "group": value,
                            "repositories": len(subset),
                            "repo_prevalence": ratio(
                                sum(row["occurrences"] > 0 for row in subset),
                                len(subset),
                            ),
                            "mean_repo_file_prevalence": _mean(
                                row["file_prevalence"] for row in subset
                            ),
                            "mean_repo_occurrences_per_kloc": _mean(
                                row["occurrences_per_kloc"] for row in subset
                            ),
                        }
                    )
    write_csv(
        destination / "idiom_spread.csv",
        spread,
        [
            "run_id",
            "ruleset_id",
            "idiom_id",
            "eligible_repositories",
            "repositories_with_detection",
            "repo_prevalence",
            "occurrences",
            "pooled_file_prevalence",
            "mean_repo_file_prevalence",
            "pooled_occurrences_per_kloc",
            "mean_repo_occurrences_per_kloc",
            "top_repo_occurrence_share",
            "concentration_hhi",
        ],
    )
    write_csv(
        destination / "repo_group_comparison.csv",
        groups,
        [
            "run_id",
            "idiom_id",
            "dimension",
            "group",
            "repositories",
            "repo_prevalence",
            "mean_repo_file_prevalence",
            "mean_repo_occurrences_per_kloc",
        ],
    )
    cooccurrence = []
    for ruleset in latest:
        rid = ruleset["ruleset_id"]
        idioms = sorted(data.targets[rid])
        pair_stats = {
            pair: {
                "common_files": 0,
                "eligible_repos": set(),
                "files_both": 0,
                "files_either": 0,
                "repo_a": set(),
                "repo_b": set(),
            }
            for pair in combinations(idioms, 2)
        }
        for snapshot in data.current:
            sid, repo = snapshot["snapshot_id"], snapshot["repo"]
            prepared = {
                idiom: (
                    data.eligible(rid, sid, idiom),
                    data.hit_files(rid, sid, idiom),
                )
                for idiom in idioms
            }
            for (a, b), stats in pair_stats.items():
                domain_a, all_a = prepared[a]
                domain_b, all_b = prepared[b]
                common = domain_a & domain_b
                if common:
                    stats["eligible_repos"].add(repo)
                stats["common_files"] += len(common)
                a_files = all_a & common
                b_files = all_b & common
                stats["files_both"] += len(a_files & b_files)
                stats["files_either"] += len(a_files | b_files)
                if a_files:
                    stats["repo_a"].add(repo)
                if b_files:
                    stats["repo_b"].add(repo)
        for (a, b), stats in pair_stats.items():
            cooccurrence.append(
                {
                    "run_id": ruleset.get("run_id"),
                    "idiom_a": a,
                    "idiom_b": b,
                    "common_eligible_files": stats["common_files"],
                    "common_eligible_repos": len(stats["eligible_repos"]),
                    "files_both": stats["files_both"],
                    "files_either": stats["files_either"],
                    "file_jaccard": (
                        ratio(stats["files_both"], stats["files_either"])
                        if stats["common_files"]
                        else None
                    ),
                    "repos_both": len(stats["repo_a"] & stats["repo_b"]),
                    "repos_either": len(stats["repo_a"] | stats["repo_b"]),
                    "repo_jaccard": (
                        jaccard(stats["repo_a"], stats["repo_b"])
                        if stats["eligible_repos"]
                        else None
                    ),
                }
            )
    write_csv(
        destination / "idiom_cooccurrence.csv",
        cooccurrence,
        [
            "run_id",
            "idiom_a",
            "idiom_b",
            "common_eligible_files",
            "common_eligible_repos",
            "files_both",
            "files_either",
            "file_jaccard",
            "repos_both",
            "repos_either",
            "repo_jaccard",
        ],
    )
    for ruleset in latest:
        run = ruleset.get("run_id", ruleset["ruleset_id"])
        safe = hash_json(run)[:12]
        selected = [row for row in rows if row["ruleset_id"] == ruleset["ruleset_id"]]
        plots.heatmap(
            destination / f"repo_prevalence_{safe}.svg",
            f"Registered-form file prevalence: {run}",
            sorted({row["idiom_id"] for row in selected}),
            sorted({row["repo"] for row in selected}),
            {
                (row["idiom_id"], row["repo"]): row["file_prevalence"]
                for row in selected
            },
            note="Denominator: successfully scanned files for that target. Full matrix in CSV.",
        )
        selected_spread = [
            row for row in spread if row["ruleset_id"] == ruleset["ruleset_id"]
        ]
        plots.bars(
            destination / f"idiom_spread_{safe}.svg",
            f"Repository prevalence: {run}",
            [(row["idiom_id"], row["repo_prevalence"]) for row in selected_spread],
            note="Fraction of eligible repositories with at least one detection.",
        )
        selected_co = [row for row in cooccurrence if row["run_id"] == run]
        labels = sorted(data.targets[ruleset["ruleset_id"]])
        matrix = {}
        for row in selected_co:
            matrix[(row["idiom_a"], row["idiom_b"])] = row["repo_jaccard"]
            matrix[(row["idiom_b"], row["idiom_a"])] = row["repo_jaccard"]
        plots.heatmap(
            destination / f"cooccurrence_{safe}.svg",
            f"Repository idiom co-occurrence: {run}",
            labels,
            labels,
            matrix,
            note="Pairwise successful domains; Jaccard of repositories with detections.",
        )
        plots.bars(
            destination / f"concentration_{safe}.svg",
            f"Occurrence concentration by idiom: {run}",
            [(row["idiom_id"], row["concentration_hhi"]) for row in selected_spread],
            note="HHI of occurrence shares across eligible repositories; high = concentrated. Undefined when no detections.",
        )
        for dimension in ("python_floor", "star_stratum", "domain"):
            selected_groups = [
                row
                for row in groups
                if row["run_id"] == run and row["dimension"] == dimension
            ]
            plots.heatmap(
                destination / f"group_density_{dimension}_{safe}.svg",
                f"Occurrence density by {dimension}: {run}",
                sorted({row["group"] for row in selected_groups}),
                sorted({row["idiom_id"] for row in selected_groups}),
                {
                    (row["group"], row["idiom_id"]): row[
                        "mean_repo_occurrences_per_kloc"
                    ]
                    for row in selected_groups
                },
                note="Mean per-repository occurrences per KLOC. Unknown groups are retained; group sample sizes in CSV.",
            )
    if not latest:
        plots.placeholder(
            destination / "repo_prevalence.svg",
            "Repository prevalence",
            "No rule set exists for the requested latest version.",
        )
    return rows


def _robustness(data: _Data, destination: Path, latest: list[dict]) -> None:
    rows, rank_rows = [], []
    for a, b in combinations(latest, 2):
        aid, bid = a["ruleset_id"], b["ruleset_id"]
        vectors = []
        for idiom in sorted(data.targets[aid] & data.targets[bid]):
            cells = []
            for snapshot in data.current:
                sid = snapshot["snapshot_id"]
                common = data.eligible(aid, sid, idiom) & data.eligible(bid, sid, idiom)
                if not common:
                    continue
                ac = len(data.hit_files(aid, sid, idiom, common))
                bc = len(data.hit_files(bid, sid, idiom, common))
                cells.append(
                    {
                        "repo": snapshot["repo"],
                        "a": ac / len(common),
                        "b": bc / len(common),
                        "common_files": len(common),
                    }
                )
            pa, pb = ratio(sum(c["a"] > 0 for c in cells), len(cells)), ratio(
                sum(c["b"] > 0 for c in cells), len(cells)
            )
            rows.append(
                {
                    "run_a": a.get("run_id"),
                    "run_b": b.get("run_id"),
                    "idiom_id": idiom,
                    "common_eligible_repositories": len(cells),
                    "repo_prevalence_a": pa,
                    "repo_prevalence_b": pb,
                    "absolute_repo_prevalence_difference": (
                        abs(pa - pb) if pa is not None else None
                    ),
                    "repo_file_prevalence_rank_spearman": spearman(
                        [c["a"] for c in cells], [c["b"] for c in cells]
                    ),
                }
            )
            if pa is not None:
                vectors.append((pa, pb))
            for cell in cells:
                rank_rows.append(
                    {
                        "run_a": a.get("run_id"),
                        "run_b": b.get("run_id"),
                        "idiom_id": idiom,
                        "repo": cell["repo"],
                        "common_files": cell["common_files"],
                        "file_prevalence_a": cell["a"],
                        "file_prevalence_b": cell["b"],
                    }
                )
        rows.append(
            {
                "run_a": a.get("run_id"),
                "run_b": b.get("run_id"),
                "idiom_id": "__idiom_prevalence_rank__",
                "common_eligible_repositories": None,
                "repo_prevalence_a": None,
                "repo_prevalence_b": None,
                "absolute_repo_prevalence_difference": None,
                "repo_file_prevalence_rank_spearman": spearman(
                    [v[0] for v in vectors], [v[1] for v in vectors]
                ),
            }
        )
    write_csv(
        destination / "mining_robustness.csv",
        rows,
        [
            "run_a",
            "run_b",
            "idiom_id",
            "common_eligible_repositories",
            "repo_prevalence_a",
            "repo_prevalence_b",
            "absolute_repo_prevalence_difference",
            "repo_file_prevalence_rank_spearman",
        ],
    )
    write_csv(
        destination / "repo_rank_inputs.csv",
        rank_rows,
        [
            "run_a",
            "run_b",
            "idiom_id",
            "repo",
            "common_files",
            "file_prevalence_a",
            "file_prevalence_b",
        ],
    )
    plots.bars(
        destination / "prevalence_sensitivity.svg",
        "Mean repository-prevalence difference across runs",
        [
            (
                idiom,
                _mean(
                    row["absolute_repo_prevalence_difference"]
                    for row in rows
                    if row["idiom_id"] == idiom
                ),
            )
            for idiom in sorted(
                {
                    row["idiom_id"]
                    for row in rows
                    if row["idiom_id"] != "__idiom_prevalence_rank__"
                }
            )
        ],
        note="Each pair uses common successfully scanned files and repositories.",
    )


def first_observed(rows: list[dict]) -> dict:
    """First sampled positive, with left/interval censoring explicitly recorded."""
    valid = sorted(
        [
            row
            for row in rows
            if row.get("eligible_files", 0) > 0 and row.get("occurrences") is not None
        ],
        key=lambda row: row["snapshot_date"],
    )
    positive = next((row for row in valid if row["occurrences"] > 0), None)
    if not positive:
        return {
            "first_observed_date": None,
            "first_observed_commit": None,
            "last_negative_date": valid[-1]["snapshot_date"] if valid else None,
            "left_censored": None,
            "observation_status": "not_observed" if valid else "no_eligible_snapshots",
            "eligible_snapshots": len(valid),
        }
    negatives = [
        row
        for row in valid
        if row["snapshot_date"] < positive["snapshot_date"]
        and row["occurrences"] == 0
        and row.get("inventory_files", row["eligible_files"]) == row["eligible_files"]
    ]
    return {
        "first_observed_date": positive["snapshot_date"],
        "first_observed_commit": positive.get("commit_sha"),
        "last_negative_date": negatives[-1]["snapshot_date"] if negatives else None,
        "left_censored": not negatives,
        "observation_status": "interval_censored" if negatives else "left_censored",
        "eligible_snapshots": len(valid),
    }


def _history_reports(
    data: _Data, destination: Path, latest: list[dict], taxonomy: dict, releases: dict
) -> None:
    rows, observations, support_changes = [], [], []
    metadata = _repo_metadata(data)
    # Same-commit time points stay in the audit, but only the earliest is evidence.
    canonical = {
        (row["repo"], row["commit_sha"]): row["snapshot_id"]
        for row in reversed(
            sorted(data.history, key=lambda row: row.get("snapshot_date", ""))
        )
    }
    all_history = sorted(
        [row for row in data.snapshots if row.get("kind") == "history"],
        key=lambda row: (row.get("repo", ""), row.get("snapshot_date", "")),
    )
    for ruleset in latest:
        rid = ruleset["ruleset_id"]
        for snapshot in all_history:
            sid = snapshot["snapshot_id"]
            canonical_id = canonical.get(
                (snapshot.get("repo"), snapshot.get("commit_sha"))
            )
            actual_sid = canonical_id or sid
            for idiom in sorted(data.targets[rid]):
                domain = (
                    data.eligible(rid, actual_sid, idiom)
                    if snapshot.get("status", "ok") == "ok"
                    else set()
                )
                matched = data.hit_files(rid, actual_sid, idiom, domain)
                occurrence_count = data.count_hits(rid, actual_sid, idiom, domain)
                sloc = sum(
                    data.files_by_snapshot[actual_sid][file].get("sloc", 0) or 0
                    for file in domain
                )
                rows.append(
                    {
                        "run_id": ruleset.get("run_id"),
                        "ruleset_id": rid,
                        "repo": snapshot["repo"],
                        "snapshot_id": sid,
                        "commit_sha": snapshot.get("commit_sha"),
                        "snapshot_date": snapshot.get("snapshot_date"),
                        "idiom_id": idiom,
                        "snapshot_status": snapshot.get("status", "ok"),
                        "repeated_commit": bool(canonical_id and canonical_id != sid),
                        "canonical_snapshot_id": actual_sid,
                        "inventory_files": len(data.files_by_snapshot[actual_sid]),
                        "eligible_files": len(domain),
                        "eligible_sloc": sloc,
                        "occurrences": occurrence_count if domain else None,
                        "matched_files": len(matched) if domain else None,
                        "file_prevalence": ratio(len(matched), len(domain)),
                        "occurrences_per_kloc": (
                            ratio(1000 * occurrence_count, sloc) if domain else None
                        ),
                        "python_floor": snapshot.get("python_floor") or "unknown",
                    }
                )
        observation_groups = defaultdict(list)
        for row in rows:
            if row["ruleset_id"] == rid and not row["repeated_commit"]:
                observation_groups[(row["repo"], row["idiom_id"])].append(row)
        for repo in sorted({snapshot["repo"] for snapshot in all_history}):
            for idiom in sorted(data.targets[rid]):
                selected = observation_groups[(repo, idiom)]
                observation = first_observed(selected)
                introduced = taxonomy.get(idiom, {}).get("introduced_in")
                release = releases.get(introduced, {}) if introduced else {}
                release_date = (
                    release.get("release_date")
                    if isinstance(release, dict)
                    else release if isinstance(release, str) else None
                )
                state = (
                    release.get("state", "unknown")
                    if isinstance(release, dict)
                    else "unknown"
                )
                lag = None
                if (
                    observation["first_observed_date"]
                    and release_date
                    and state == "actual"
                ):
                    lag = (
                        date.fromisoformat(observation["first_observed_date"][:10])
                        - date.fromisoformat(release_date[:10])
                    ).days
                observations.append(
                    {
                        "run_id": ruleset.get("run_id"),
                        "repo": repo,
                        "idiom_id": idiom,
                        **observation,
                        "introduced_in": introduced,
                        "python_release_date": release_date,
                        "release_date_state": state,
                        "days_from_release_to_first_observed": lag,
                        "lag_note": (
                            "First sampled detection, not exact adoption; left-censored lags are bounds."
                            if lag is not None
                            else "Release unavailable/non-actual or no observed detection."
                        ),
                        "unavailable_snapshots": sum(
                            row["eligible_files"] == 0 for row in selected
                        ),
                    }
                )
    for repo in sorted({snapshot["repo"] for snapshot in data.history}):
        snapshots = sorted(
            [snapshot for snapshot in data.history if snapshot["repo"] == repo],
            key=lambda row: row.get("snapshot_date", ""),
        )
        previous = None
        for snapshot in snapshots:
            floor = snapshot.get("python_floor")
            if floor and previous and floor != previous.get("python_floor"):
                support_changes.append(
                    {
                        "repo": repo,
                        "snapshot_date": snapshot.get("snapshot_date"),
                        "commit_sha": snapshot.get("commit_sha"),
                        "previous_observed_date": previous.get("snapshot_date"),
                        "python_floor_before": previous.get("python_floor"),
                        "python_floor_after": floor,
                        "domain": metadata.get(repo, {}).get("domain", "unknown"),
                    }
                )
            if floor:
                previous = snapshot
    write_csv(
        destination / "adoption_timeseries.csv",
        rows,
        [
            "run_id",
            "ruleset_id",
            "repo",
            "snapshot_id",
            "commit_sha",
            "snapshot_date",
            "idiom_id",
            "snapshot_status",
            "repeated_commit",
            "canonical_snapshot_id",
            "inventory_files",
            "eligible_files",
            "eligible_sloc",
            "occurrences",
            "matched_files",
            "file_prevalence",
            "occurrences_per_kloc",
            "python_floor",
        ],
    )
    write_csv(
        destination / "first_observed_use.csv",
        observations,
        [
            "run_id",
            "repo",
            "idiom_id",
            "first_observed_date",
            "first_observed_commit",
            "last_negative_date",
            "left_censored",
            "observation_status",
            "eligible_snapshots",
            "introduced_in",
            "python_release_date",
            "release_date_state",
            "days_from_release_to_first_observed",
            "lag_note",
            "unavailable_snapshots",
        ],
    )
    write_csv(
        destination / "support_change_events.csv",
        support_changes,
        [
            "repo",
            "snapshot_date",
            "commit_sha",
            "previous_observed_date",
            "python_floor_before",
            "python_floor_after",
            "domain",
        ],
    )
    aggregates = []
    aggregate_groups = defaultdict(list)
    for row in rows:
        aggregate_groups[(row["run_id"], row["idiom_id"], row["snapshot_date"])].append(
            row
        )
    for (run, idiom, point), selected in sorted(aggregate_groups.items()):
        valid = [row for row in selected if row["eligible_files"]]
        aggregates.append(
            {
                "run_id": run,
                "idiom_id": idiom,
                "snapshot_date": point,
                "eligible_repositories": len(valid),
                "unique_commits": len(
                    {(row["repo"], row["commit_sha"]) for row in valid}
                ),
                "repeated_commit_timepoints": sum(
                    row["repeated_commit"] for row in valid
                ),
                "mean_repo_occurrences_per_kloc": _mean(
                    row["occurrences_per_kloc"] for row in valid
                ),
                "mean_repo_file_prevalence": _mean(
                    row["file_prevalence"] for row in valid
                ),
                "repo_prevalence": ratio(
                    sum(row["occurrences"] > 0 for row in valid), len(valid)
                ),
            }
        )
    write_csv(
        destination / "adoption_aggregate.csv",
        aggregates,
        [
            "run_id",
            "idiom_id",
            "snapshot_date",
            "eligible_repositories",
            "unique_commits",
            "repeated_commit_timepoints",
            "mean_repo_occurrences_per_kloc",
            "mean_repo_file_prevalence",
            "repo_prevalence",
        ],
    )
    for idiom in sorted({row["idiom_id"] for row in aggregates}):
        safe = hash_json(idiom)[:12]
        series = {}
        for run in sorted({row["run_id"] for row in aggregates}):
            series[run] = [
                (row["snapshot_date"], row["mean_repo_occurrences_per_kloc"])
                for row in aggregates
                if row["run_id"] == run and row["idiom_id"] == idiom
            ]
        plots.lines(
            destination / f"density_{safe}.svg",
            f"Historical occurrence density: {idiom}",
            series,
            note="Equal repository weights; repeated unchanged commits are time points, not independent evidence. Cohort coverage in CSV.",
        )
        prevalence = {
            run: [
                (row["snapshot_date"], row["mean_repo_file_prevalence"])
                for row in aggregates
                if row["run_id"] == run and row["idiom_id"] == idiom
            ]
            for run in sorted({row["run_id"] for row in aggregates})
        }
        coverage = {
            run: [
                (row["snapshot_date"], float(row["eligible_repositories"]))
                for row in aggregates
                if row["run_id"] == run and row["idiom_id"] == idiom
            ]
            for run in sorted({row["run_id"] for row in aggregates})
        }
        plots.lines(
            destination / f"file_prevalence_{safe}.svg",
            f"Historical registered-form file prevalence: {idiom}",
            prevalence,
            note="Equal repository weights; pooled rule forms do not imply modern syntax adoption.",
        )
        plots.lines(
            destination / f"cohort_coverage_{safe}.svg",
            f"Historical eligible repository count: {idiom}",
            coverage,
            note="Changing cohort coverage can affect aggregate trends; review alongside density and prevalence.",
        )
    if not any(row.get("eligible_files") for row in rows):
        plots.placeholder(
            destination / "adoption_timeseries.svg",
            "Historical idiom adoption",
            "No eligible historical scans. Acquire and scan history before interpreting adoption.",
        )
    else:
        plots.bars(
            destination / "first_observed_lag.svg",
            "First-observed lag after Python release (days)",
            [
                (
                    f'{row["run_id"]} / {row["repo"]} / {row["idiom_id"]}',
                    row["days_from_release_to_first_observed"],
                )
                for row in observations
                if not row["left_censored"]
                and row["days_from_release_to_first_observed"] is not None
            ],
            note="Only interval-censored first observations and actual release dates; CSV contains left-censored cases too.",
        )


def _quality(data: _Data, destination: Path) -> None:
    rows = []
    for (rid, sid), job in sorted(data.jobs.items()):
        status = data.status[(rid, sid)]
        counts = data.file_status_counts[(rid, sid)]
        rows.append(
            {
                "ruleset_id": rid,
                "snapshot_id": sid,
                "status": status.get("status"),
                "inventory_files": len(data.files_by_snapshot[sid]),
                "file_status_rows": sum(counts.values()),
                "ok_files": counts.get("ok", 0),
                "parse_errors": counts.get("parse_error", 0),
                "source_errors": counts.get("source_error", 0),
                "rule_errors": counts.get("rule_error", 0),
                "occurrences": data.occurrence_count(rid, sid),
                "status_path": job.get("status_path"),
                "file_status_path": job.get("file_status_path"),
                "errors": status.get("errors", status.get("error")),
            }
        )
    write_csv(
        destination / "scan_quality.csv",
        rows,
        [
            "ruleset_id",
            "snapshot_id",
            "status",
            "inventory_files",
            "file_status_rows",
            "ok_files",
            "parse_errors",
            "source_errors",
            "rule_errors",
            "occurrences",
            "status_path",
            "file_status_path",
            "errors",
        ],
    )
    invalid = []
    for ruleset in data.rulesets:
        for rule in ruleset.get("rules", []):
            if not rule.get("valid", False):
                invalid.append(
                    {
                        "ruleset_id": ruleset["ruleset_id"],
                        "run_id": ruleset.get("run_id"),
                        "python_version": ruleset.get("python_version"),
                        "rule_id": rule.get("rule_id"),
                        "idiom_id": rule.get("idiom_id"),
                        "error": rule.get("error"),
                    }
                )
    write_csv(
        destination / "invalid_rules.csv",
        invalid,
        ["ruleset_id", "run_id", "python_version", "rule_id", "idiom_id", "error"],
    )
    snapshots = []
    seen = {}
    for row in sorted(
        data.snapshots,
        key=lambda row: (row.get("snapshot_date", ""), row["snapshot_id"]),
    ):
        key = (row.get("repo"), row.get("commit_sha"), row.get("kind"))
        repeated = bool(row.get("commit_sha") and key in seen)
        snapshots.append(
            {
                "snapshot_id": row["snapshot_id"],
                "repo": row.get("repo"),
                "kind": row.get("kind"),
                "snapshot_date": row.get("snapshot_date"),
                "commit_sha": row.get("commit_sha"),
                "status": row.get("status", "ok"),
                "repeated_commit": repeated,
                "first_snapshot_same_commit": seen.get(key),
            }
        )
        if row.get("commit_sha"):
            seen.setdefault(key, row["snapshot_id"])
    write_csv(
        destination / "snapshot_coverage.csv",
        snapshots,
        [
            "snapshot_id",
            "repo",
            "kind",
            "snapshot_date",
            "commit_sha",
            "status",
            "repeated_commit",
            "first_snapshot_same_commit",
        ],
    )
    plots.bars(
        destination / "scan_failures.svg",
        "Scan file failures",
        [
            (
                row["ruleset_id"] + " / " + row["snapshot_id"],
                row["parse_errors"] + row["source_errors"] + row["rule_errors"],
            )
            for row in rows
        ],
        note="Inspect scan_quality.csv and per-job status files before interpreting low match counts.",
    )


def generate_reports(
    output: Path,
    *,
    latest_version: str = "3.15",
    overlap_threshold: float = 0.5,
    taxonomy_path: Path | None = None,
    releases_path: Path | None = None,
    generation_logs: Path | None = None,
    experiments: list[str] | None = None,
) -> dict:
    """Generate all experiment CSVs and standalone SVG plots from saved scans."""
    if not 0 < overlap_threshold <= 1:
        raise ValueError("overlap_threshold must be in (0, 1]")
    selected = set(
        experiments or ["models", "versions", "repositories", "history", "quality"]
    ) | {"quality"}
    unknown = selected - {"models", "versions", "repositories", "history", "quality"}
    if unknown:
        raise ValueError(f"Unknown report experiments: {sorted(unknown)}")
    output = Path(output)
    with closing(_Data(output)) as data:
        return _generate_reports(
            data,
            output,
            selected,
            latest_version,
            overlap_threshold,
            taxonomy_path,
            releases_path,
            generation_logs,
        )


def _generate_reports(
    data,
    output,
    selected,
    latest_version,
    overlap_threshold,
    taxonomy_path,
    releases_path,
    generation_logs,
):
    destination = output / "reports"
    latest = data.latest(latest_version)
    taxonomy = _taxonomy(taxonomy_path)
    releases = (
        read_json(releases_path) if releases_path and releases_path.exists() else {}
    )
    agreement, repo_rows = [], []
    if "models" in selected:
        agreement = _model_reports(
            data, destination / "models", latest, overlap_threshold
        )
        _robustness(data, destination / "models", latest)
    if "versions" in selected:
        if "models" not in selected:
            agreement = _collect_agreement(data, latest, overlap_threshold)
        _version_reports(
            data,
            destination / "versions",
            overlap_threshold,
            agreement,
            taxonomy,
            generation_logs,
        )
    if "repositories" in selected:
        print("[report] Repository prevalence and co-occurrence", flush=True)
        repo_rows = _repository_reports(data, destination / "repositories", latest)
    if "history" in selected:
        print("[report] Historical density and first observations", flush=True)
        _history_reports(data, destination / "history", latest, taxonomy, releases)
    print("[report] Scan quality and coverage", flush=True)
    _quality(data, destination / "quality")
    summary = {
        "schema_version": 1,
        "generated_at": now_utc(),
        "latest_version": latest_version,
        "overlap_threshold": overlap_threshold,
        "experiments": sorted(selected),
        "occurrence_store": data.store_manifest,
        "counts": {
            "selected_repositories": len(data.repos),
            "current_unique_snapshots": len(data.current),
            "historical_unique_snapshots": len(data.history),
            "rulesets": len(data.rulesets),
            "latest_rulesets": len(latest),
            "scan_jobs": len(data.jobs),
            "repo_idiom_cells": len(repo_rows),
        },
        "constants": {
            "models": "Same current commit SHAs, files, parser, target definitions, and latest rule version; common successful file-target domains.",
            "versions": "Same current code, parser, and run; only rule snapshot varies.",
            "repositories": "Latest detector snapshot and file policy held constant within each run.",
            "history": "Latest detectors and parser held constant across historical code snapshots.",
        },
        "policies": {
            "primary_unit": "exact-span-deduplicated target occurrence",
            "overlap": "Maximum-cardinality one-to-one matching of byte spans in the same snapshot/file/idiom, with IoU threshold; no transitive merging.",
            "forms": "All rule forms are target occurrences; no modern/legacy classification or adoption claim is inferred from form labels.",
            "empty_union": "Jaccard null; excluded from macro agreement.",
            "failures": "Invalid/missing detectors and failed file-target pairs excluded from eligible denominators; absence of a status is not zero.",
            "repeated_commits": "Deduplicated for comparison and first-observation evidence; retained and flagged in historical time series.",
            "plot_names": "Some per-run/idiom SVG filenames use stable 12-character hashes; titles name the run/idiom.",
        },
        "limitations": [
            "Descriptive detections are not correctness measurements.",
            "All forms include legacy-side rules; first detection of a target is not necessarily adoption of its modern form.",
            "No generation effort inferred without logs.",
            "A rule snapshot comparison does not test parser upgrades.",
            "Candidate sampling supports exploratory conclusions, not ecosystem-wide representative estimates.",
            "Historical first observations are censored by sampling, coverage, and detector behavior; lag uses actual release dates only.",
            "Pairwise domains may differ: use exported common-file counts when comparing pairs.",
            "Rule IDs identify changes across snapshots; renames appear as removal and addition.",
            "Expected/provisional Python release dates are exported but excluded from release-lag calculations.",
        ],
        "artifacts": sorted(
            str(path.relative_to(output))
            for scope in selected
            for path in (destination / scope).rglob("*")
            if path.is_file()
        ),
    }
    write_json(destination / "index.json", summary)
    return summary
