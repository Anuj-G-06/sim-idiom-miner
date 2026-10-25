"""Stream the active occurrence shards into one compressed analysis table."""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
import os
import tempfile
from pathlib import Path

from .common import hash_json, read_json, read_jsonl, write_json

FIELDS = [
    "ruleset_id",
    "run_id",
    "model_id",
    "rule_python_version",
    "snapshot_id",
    "snapshot_kind",
    "snapshot_date",
    "repo",
    "commit_sha",
    "file_path",
    "content_sha256",
    "python_floor",
    "idiom_id",
    "pep",
    "line_start",
    "line_end",
    "col_start",
    "col_end",
    "start_byte",
    "end_byte",
    "matched_sha256",
    "rule_ids",
    "forms",
    "form_statuses",
    "target_complete",
]


def export_occurrences(output: Path) -> dict:
    """Export all active hits, retaining incomplete-target markers and run IDs.

    Rows are exact-span-deduplicated within a job by the scanner. The export
    intentionally retains different rule/source snapshots as separate rows.
    File-status and inventory artifacts supply zero-hit/failure denominators.
    """
    output = Path(output)
    index = read_json(output / "scan_index.json")
    snapshots = {
        row["snapshot_id"]: row for row in read_jsonl(output / "snapshots.jsonl")
    }
    jobs = [row for row in index["jobs"] if row.get("occurrences_path")]
    identity = hash_json(
        [
            [
                (row["ruleset_id"], row["snapshot_id"], row.get("artifact_sha256"))
                for row in jobs
            ],
            snapshots,
            FIELDS,
        ]
    )
    destination = output / "occurrences.csv.gz"
    manifest_path = output / "occurrences_export.json"
    if destination.exists() and manifest_path.exists():
        saved = read_json(manifest_path)
        if saved.get("identity_sha256") == identity and saved.get(
            "artifact_sha256"
        ) == _file_sha(destination):
            print(f"[export] Reusing verified {destination.name}", flush=True)
            return saved
    handle = tempfile.NamedTemporaryFile(
        dir=output, prefix=".occurrences.", suffix=".csv.gz", delete=False
    )
    temporary = Path(handle.name)
    handle.close()
    count = 0
    print(f"[export] Stream {len(jobs):,} jobs into {destination.name}", flush=True)
    try:
        with gzip.open(
            temporary, "wt", encoding="utf-8", newline="", compresslevel=1
        ) as stream:
            writer = csv.DictWriter(
                stream, FIELDS, lineterminator="\n", extrasaction="ignore"
            )
            writer.writeheader()
            for position, job in enumerate(jobs, 1):
                path = output / job["occurrences_path"]
                expected = job.get("artifact_sha256", {}).get("occurrences")
                digest = hashlib.sha256()
                snapshot = snapshots[job["snapshot_id"]]
                with path.open("rb") as source:
                    for line in source:
                        digest.update(line)
                        if not line.strip():
                            continue
                        row = json.loads(line)
                        row.update(
                            rule_python_version=row.pop("python_version", None),
                            snapshot_kind=snapshot["kind"],
                            snapshot_date=snapshot["snapshot_date"],
                            python_floor=snapshot.get("python_floor"),
                        )
                        writer.writerow(
                            {
                                key: (
                                    json.dumps(
                                        value, ensure_ascii=False, sort_keys=True
                                    )
                                    if isinstance(value, (list, dict))
                                    else value
                                )
                                for key, value in row.items()
                            }
                        )
                        count += 1
                        if count % 250_000 == 0:
                            print(
                                f"[export] {count:,} rows; job {position}/{len(jobs)}",
                                flush=True,
                            )
                if expected and digest.hexdigest() != expected:
                    raise ValueError(
                        f"Occurrence export source hash differs from scan index: {path}"
                    )
        os.replace(temporary, destination)
    finally:
        if temporary.exists():
            temporary.unlink()
    manifest = {
        "schema_version": 1,
        "path": destination.name,
        "rows": count,
        "identity_sha256": identity,
        "artifact_sha256": _file_sha(destination),
        "fields": FIELDS,
        "units": "One row per rule-set/source-snapshot/file/idiom/exact span; incomplete targets retained explicitly.",
        "denominators": "Use files.jsonl and jobs/*/*/file_status.jsonl; missing hits alone do not establish successful zero detections.",
    }
    write_json(manifest_path, manifest)
    return manifest


def _file_sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
