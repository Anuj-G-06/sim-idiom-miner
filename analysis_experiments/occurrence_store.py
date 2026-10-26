"""Bounded-memory SQLite storage for occurrence scan shards.

The scanner deliberately writes one JSONL artifact per ruleset/snapshot job.
Those artifacts are convenient provenance, but loading all of them into Python
at once is prohibitively expensive for a large experiment.  This module turns
the active artifacts named by ``scan_index.json`` into a compact, queryable
SQLite database without retaining more than one insertion batch in memory.

The JSONL files remain the source of truth.  Every build or resume streams and
checks their SHA-256 digests against the scan index.  Complete, unchanged jobs
are verified and reused; changed, incomplete, or newly indexed jobs are
transactionally replaced.  Jobs removed from the active index are removed from
the database.  An incompatible database schema is rebuilt automatically.

``OccurrenceStore.iter_hits`` reconstructs the fields consumed by the report
code.  The scanner already exact-span-deduplicates its output.  For defensive
compatibility with older artifacts, ordered iteration also pools adjacent exact
duplicates and unions their rule/form-status lists.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import sys
from collections.abc import Callable, Iterator, Set
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .common import hash_json, read_json, read_jsonl

SCHEMA_VERSION = 2
DEFAULT_DATABASE_NAME = "occurrence_store.sqlite3"
_INSERT_FIELDS = 10_000
_PROGRESS_ROWS = 250_000


def _now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _stream_sha256(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def _resolve(output: Path, value: str | os.PathLike[str]) -> Path:
    path = Path(value)
    return path.resolve() if path.is_absolute() else (output / path).resolve()


def _json_array(value: Any, field: str, source: Path, line_number: int) -> str:
    if value is None:
        value = []
    if not isinstance(value, list):
        raise ValueError(f"{source}:{line_number}: {field} must be a JSON array")
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _integer(value: Any, field: str, source: Path, line_number: int) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError(f"{source}:{line_number}: {field} must be an integer")
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{source}:{line_number}: {field} must be an integer") from exc


def _emit(progress: bool | Callable[[str], None], message: str) -> None:
    if callable(progress):
        progress(message)
    elif progress:
        print(message, file=sys.stderr, flush=True)


def _status_artifact_hash(output: Path, job: dict) -> str | None:
    expected = job.get("artifact_sha256", {}).get("occurrences")
    if expected:
        return str(expected).lower()
    status_value = job.get("status_path")
    if not status_value:
        return None
    status_path = _resolve(output, status_value)
    if not status_path.is_file():
        return None
    return (
        str(
            read_json(status_path).get("artifact_sha256", {}).get("occurrences") or ""
        ).lower()
        or None
    )


def _active_jobs(output: Path, index: dict) -> list[dict]:
    """Return canonical active occurrence jobs and reject ambiguous inputs."""
    snapshots = (
        {row["snapshot_id"]: row for row in read_jsonl(output / "snapshots.jsonl")}
        if (output / "snapshots.jsonl").exists()
        else {}
    )
    registry = (
        read_json(output / "rulesets.json")
        if (output / "rulesets.json").exists()
        else []
    )
    rulesets = {
        row["ruleset_id"]: row
        for row in (
            registry.get("rulesets", []) if isinstance(registry, dict) else registry
        )
    }
    jobs = []
    seen = set()
    for ordinal, source in enumerate(index.get("jobs", [])):
        occurrence_value = source.get("occurrences_path")
        if not occurrence_value:
            continue
        ruleset_id, snapshot_id = source.get("ruleset_id"), source.get("snapshot_id")
        if not ruleset_id or not snapshot_id:
            raise ValueError(f"Scan job {ordinal + 1} has no ruleset/snapshot ID")
        key = (str(ruleset_id), str(snapshot_id))
        if key in seen:
            raise ValueError(f"Duplicate active scan job: {key}")
        seen.add(key)
        expected = _status_artifact_hash(output, source)
        if (
            not expected
            or len(expected) != 64
            or any(character not in "0123456789abcdef" for character in expected)
        ):
            raise ValueError(
                f"Active scan job {key} has no valid occurrence artifact SHA-256"
            )
        path = _resolve(output, occurrence_value)
        ruleset = rulesets.get(key[0], {})
        snapshot = snapshots.get(key[1], {})
        jobs.append(
            {
                "ordinal": ordinal,
                "ruleset_id": key[0],
                "snapshot_id": key[1],
                "run_id": source.get("run_id", ruleset.get("run_id")),
                "model_id": source.get("model_id", ruleset.get("model_id")),
                "python_version": source.get(
                    "python_version", ruleset.get("python_version")
                ),
                "repo": source.get("repo", snapshot.get("repo")),
                "commit_sha": source.get("commit_sha", snapshot.get("commit_sha")),
                "source_path": str(path),
                "artifact_sha256": expected,
                "expected_rows": (
                    int(source["occurrence_count"])
                    if source.get("occurrence_count") is not None
                    else None
                ),
            }
        )
    return jobs


def _identity(index: dict, jobs: list[dict]) -> str:
    # Deliberately excludes transient fields such as ``resumed`` and elapsed
    # time.  The identity describes exactly the active occurrence artifacts and
    # the stable metadata reconstructed by queries.
    stable = [
        {
            key: job.get(key)
            for key in (
                "ordinal",
                "ruleset_id",
                "snapshot_id",
                "run_id",
                "model_id",
                "python_version",
                "repo",
                "commit_sha",
                "source_path",
                "artifact_sha256",
                "expected_rows",
            )
        }
        for job in jobs
    ]
    return hash_json(
        {
            "store_schema": SCHEMA_VERSION,
            "scan_schema": index.get("schema_version"),
            "scanner_version": index.get("scanner_version"),
            "latest_version": index.get("latest_version"),
            "jobs": stable,
        }
    )


_SCHEMA = """
CREATE TABLE IF NOT EXISTS metadata (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS jobs (
    job_id INTEGER PRIMARY KEY,
    ordinal INTEGER NOT NULL,
    ruleset_id TEXT NOT NULL,
    snapshot_id TEXT NOT NULL,
    run_id TEXT,
    model_id TEXT,
    python_version TEXT,
    repo TEXT,
    commit_sha TEXT,
    source_path TEXT NOT NULL,
    artifact_sha256 TEXT NOT NULL,
    source_bytes INTEGER,
    source_rows INTEGER,
    stored_rows INTEGER,
    state TEXT NOT NULL,
    UNIQUE (ruleset_id, snapshot_id)
);

CREATE TABLE IF NOT EXISTS source_files (
    file_id INTEGER PRIMARY KEY,
    snapshot_id TEXT NOT NULL,
    file_path TEXT NOT NULL,
    content_sha256 TEXT,
    UNIQUE (snapshot_id, file_path)
);

CREATE TABLE IF NOT EXISTS idioms (
    idiom_key INTEGER PRIMARY KEY,
    idiom_id TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS signatures (
    signature_id INTEGER PRIMARY KEY,
    rule_ids_json TEXT NOT NULL,
    form_statuses_json TEXT NOT NULL,
    UNIQUE (rule_ids_json, form_statuses_json)
);

CREATE TABLE IF NOT EXISTS occurrences (
    occurrence_id INTEGER PRIMARY KEY,
    job_id INTEGER NOT NULL REFERENCES jobs(job_id) ON DELETE CASCADE,
    file_id INTEGER NOT NULL REFERENCES source_files(file_id),
    idiom_key INTEGER NOT NULL REFERENCES idioms(idiom_key),
    signature_id INTEGER NOT NULL REFERENCES signatures(signature_id),
    pep INTEGER,
    line_start INTEGER,
    line_end INTEGER,
    col_start INTEGER,
    col_end INTEGER,
    start_byte INTEGER,
    end_byte INTEGER,
    matched_sha256 TEXT,
    target_complete INTEGER
);

-- Retain this small index during ingestion so job replacement, resume counts,
-- and cascading deletions never scan the entire occurrence table.
CREATE INDEX IF NOT EXISTS idx_occurrences_job ON occurrences(job_id);

CREATE TABLE IF NOT EXISTS hit_counts (
    job_id INTEGER NOT NULL REFERENCES jobs(job_id) ON DELETE CASCADE,
    idiom_key INTEGER NOT NULL REFERENCES idioms(idiom_key),
    file_id INTEGER NOT NULL REFERENCES source_files(file_id),
    occurrence_count INTEGER NOT NULL,
    PRIMARY KEY (job_id, idiom_key, file_id)
) WITHOUT ROWID;

CREATE VIEW IF NOT EXISTS occurrence_rows AS
SELECT
    o.occurrence_id,
    j.ruleset_id,
    j.run_id,
    j.model_id,
    j.python_version,
    j.snapshot_id,
    j.repo,
    j.commit_sha,
    f.file_path,
    f.content_sha256,
    i.idiom_id,
    o.pep,
    o.line_start,
    o.line_end,
    o.col_start,
    o.col_end,
    o.start_byte,
    o.end_byte,
    o.matched_sha256,
    s.rule_ids_json,
    s.form_statuses_json,
    o.target_complete
FROM occurrences AS o
JOIN jobs AS j ON j.job_id = o.job_id
JOIN source_files AS f ON f.file_id = o.file_id
JOIN idioms AS i ON i.idiom_key = o.idiom_key
JOIN signatures AS s ON s.signature_id = o.signature_id
WHERE j.state = 'complete';
"""


_SECONDARY_INDEXES = {
    "idx_jobs_ruleset": "CREATE INDEX idx_jobs_ruleset ON jobs(ruleset_id)",
    "idx_jobs_snapshot": "CREATE INDEX idx_jobs_snapshot ON jobs(snapshot_id)",
    "idx_jobs_repo": "CREATE INDEX idx_jobs_repo ON jobs(repo)",
    "idx_files_path": "CREATE INDEX idx_files_path ON source_files(file_path, snapshot_id)",
    "idx_occurrences_job_target": (
        "CREATE INDEX idx_occurrences_job_target "
        "ON occurrences(job_id, idiom_key, file_id, start_byte, end_byte)"
    ),
}


def _connect_write(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(path, timeout=60)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("PRAGMA synchronous = NORMAL")
    connection.execute("PRAGMA temp_store = FILE")
    connection.execute("PRAGMA cache_size = -65536")
    connection.execute("PRAGMA busy_timeout = 60000")
    return connection


def _metadata(connection: sqlite3.Connection) -> dict[str, str]:
    try:
        return {
            row[0]: row[1]
            for row in connection.execute("SELECT key, value FROM metadata")
        }
    except sqlite3.DatabaseError:
        return {}


def _set_metadata(connection: sqlite3.Connection, **values: Any) -> None:
    connection.executemany(
        "INSERT INTO metadata(key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        [(key, str(value)) for key, value in values.items()],
    )


def _drop_secondary_indexes(connection: sqlite3.Connection) -> None:
    for name in _SECONDARY_INDEXES:
        connection.execute(f"DROP INDEX IF EXISTS {name}")


def _create_secondary_indexes(
    connection: sqlite3.Connection, progress: bool | Callable[[str], None]
) -> None:
    for index, (name, sql) in enumerate(_SECONDARY_INDEXES.items(), 1):
        _emit(progress, f"[index {index}/{len(_SECONDARY_INDEXES)}] {name}")
        connection.execute(
            sql.replace("CREATE INDEX ", "CREATE INDEX IF NOT EXISTS ", 1)
        )


def _remove_database(path: Path) -> None:
    for candidate in (path, Path(f"{path}-wal"), Path(f"{path}-shm")):
        try:
            candidate.unlink()
        except FileNotFoundError:
            pass


def _compatible_database(path: Path) -> bool:
    if not path.exists():
        return True
    try:
        connection = sqlite3.connect(path)
        try:
            result = connection.execute("PRAGMA quick_check").fetchone()
            metadata = _metadata(connection)
            return result == ("ok",) and metadata.get("schema_version") == str(
                SCHEMA_VERSION
            )
        finally:
            connection.close()
    except sqlite3.DatabaseError:
        return False


def _upsert_job(connection: sqlite3.Connection, job: dict, state: str) -> int:
    connection.execute(
        """
        INSERT INTO jobs(
            ordinal, ruleset_id, snapshot_id, run_id, model_id, python_version,
            repo, commit_sha, source_path, artifact_sha256, state
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(ruleset_id, snapshot_id) DO UPDATE SET
            ordinal=excluded.ordinal,
            run_id=excluded.run_id,
            model_id=excluded.model_id,
            python_version=excluded.python_version,
            repo=excluded.repo,
            commit_sha=excluded.commit_sha,
            source_path=excluded.source_path,
            artifact_sha256=excluded.artifact_sha256,
            state=excluded.state
        """,
        (
            job["ordinal"],
            job["ruleset_id"],
            job["snapshot_id"],
            job["run_id"],
            job["model_id"],
            job["python_version"],
            job["repo"],
            job["commit_sha"],
            job["source_path"],
            job["artifact_sha256"],
            state,
        ),
    )
    row = connection.execute(
        "SELECT job_id FROM jobs WHERE ruleset_id=? AND snapshot_id=?",
        (job["ruleset_id"], job["snapshot_id"]),
    ).fetchone()
    return int(row[0])


def _dimension_id(
    connection: sqlite3.Connection,
    table: str,
    id_column: str,
    columns: tuple[str, ...],
    values: tuple[Any, ...],
) -> int:
    names = ", ".join(columns)
    placeholders = ", ".join("?" for _ in columns)
    connection.execute(
        f"INSERT OR IGNORE INTO {table}({names}) VALUES ({placeholders})", values
    )
    condition = " AND ".join(f"{column}=?" for column in columns)
    row = connection.execute(
        f"SELECT {id_column} FROM {table} WHERE {condition}", values
    ).fetchone()
    if row is None:  # pragma: no cover - guarded by schema and transaction
        raise RuntimeError(f"Could not resolve {table} dimension")
    return int(row[0])


def _import_job(
    connection: sqlite3.Connection,
    job: dict,
    job_id: int,
    batch_size: int,
    progress: bool | Callable[[str], None],
    label: str,
) -> tuple[int, int, int]:
    source = Path(job["source_path"])
    if not source.is_file():
        raise FileNotFoundError(f"Occurrence artifact does not exist: {source}")
    digest = hashlib.sha256()
    source_bytes = 0
    source_rows = 0
    inserted_rows = 0
    idioms = {
        row["idiom_id"]: int(row["idiom_key"])
        for row in connection.execute("SELECT idiom_key, idiom_id FROM idioms")
    }
    signatures = {
        (row["rule_ids_json"], row["form_statuses_json"]): int(row["signature_id"])
        for row in connection.execute(
            "SELECT signature_id, rule_ids_json, form_statuses_json FROM signatures"
        )
    }
    previous_file: tuple[str, str | None, int] | None = None
    batch = []
    insert_sql = """
        INSERT INTO occurrences(
            job_id, file_id, idiom_key, signature_id, pep,
            line_start, line_end, col_start, col_end,
            start_byte, end_byte, matched_sha256, target_complete
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """

    def flush() -> None:
        nonlocal inserted_rows
        if batch:
            connection.executemany(insert_sql, batch)
            inserted_rows += len(batch)
            batch.clear()

    connection.execute("DELETE FROM occurrences WHERE job_id=?", (job_id,))
    with source.open("rb") as stream:
        for line_number, raw in enumerate(stream, 1):
            digest.update(raw)
            source_bytes += len(raw)
            if not raw.strip():
                continue
            try:
                row = json.loads(raw)
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValueError(
                    f"{source}:{line_number}: invalid JSON object"
                ) from exc
            if not isinstance(row, dict):
                raise ValueError(f"{source}:{line_number}: expected a JSON object")
            if row.get("ruleset_id") != job["ruleset_id"]:
                raise ValueError(f"{source}:{line_number}: ruleset_id differs from job")
            if row.get("snapshot_id") != job["snapshot_id"]:
                raise ValueError(
                    f"{source}:{line_number}: snapshot_id differs from job"
                )
            file_path = row.get("file_path")
            idiom_id = row.get("idiom_id")
            if not isinstance(file_path, str) or not file_path:
                raise ValueError(f"{source}:{line_number}: missing file_path")
            if not isinstance(idiom_id, str) or not idiom_id:
                raise ValueError(f"{source}:{line_number}: missing idiom_id")
            content_sha256 = row.get("content_sha256")
            if previous_file is None or previous_file[:2] != (
                file_path,
                content_sha256,
            ):
                file_id = _dimension_id(
                    connection,
                    "source_files",
                    "file_id",
                    ("snapshot_id", "file_path"),
                    (job["snapshot_id"], file_path),
                )
                saved_hash = connection.execute(
                    "SELECT content_sha256 FROM source_files WHERE file_id=?",
                    (file_id,),
                ).fetchone()[0]
                if saved_hash is not None and content_sha256 is not None:
                    if saved_hash != content_sha256:
                        raise ValueError(
                            f"{source}:{line_number}: conflicting content SHA-256 "
                            f"for {job['snapshot_id']}/{file_path}"
                        )
                elif saved_hash is None and content_sha256 is not None:
                    connection.execute(
                        "UPDATE source_files SET content_sha256=? WHERE file_id=?",
                        (content_sha256, file_id),
                    )
                previous_file = (file_path, content_sha256, file_id)
            else:
                file_id = previous_file[2]
            idiom_key = idioms.get(idiom_id)
            if idiom_key is None:
                idiom_key = _dimension_id(
                    connection,
                    "idioms",
                    "idiom_key",
                    ("idiom_id",),
                    (idiom_id,),
                )
                idioms[idiom_id] = idiom_key
            rule_ids = _json_array(row.get("rule_ids"), "rule_ids", source, line_number)
            form_statuses = _json_array(
                row.get("form_statuses"), "form_statuses", source, line_number
            )
            signature_key = (rule_ids, form_statuses)
            signature_id = signatures.get(signature_key)
            if signature_id is None:
                signature_id = _dimension_id(
                    connection,
                    "signatures",
                    "signature_id",
                    ("rule_ids_json", "form_statuses_json"),
                    signature_key,
                )
                signatures[signature_key] = signature_id
            complete = row.get("target_complete")
            if complete is not None and not isinstance(complete, bool):
                raise ValueError(
                    f"{source}:{line_number}: target_complete must be boolean or null"
                )
            batch.append(
                (
                    job_id,
                    file_id,
                    idiom_key,
                    signature_id,
                    _integer(row.get("pep"), "pep", source, line_number),
                    _integer(row.get("line_start"), "line_start", source, line_number),
                    _integer(row.get("line_end"), "line_end", source, line_number),
                    _integer(row.get("col_start"), "col_start", source, line_number),
                    _integer(row.get("col_end"), "col_end", source, line_number),
                    _integer(row.get("start_byte"), "start_byte", source, line_number),
                    _integer(row.get("end_byte"), "end_byte", source, line_number),
                    row.get("matched_sha256"),
                    None if complete is None else int(complete),
                )
            )
            source_rows += 1
            if len(batch) >= batch_size:
                flush()
            if source_rows % _PROGRESS_ROWS == 0:
                _emit(progress, f"{label}: {source_rows:,} rows")
    flush()
    actual = digest.hexdigest()
    if actual != job["artifact_sha256"]:
        raise ValueError(
            f"Occurrence artifact hash mismatch: {source}; "
            f"expected {job['artifact_sha256']}, got {actual}"
        )
    if job["expected_rows"] is not None and source_rows != job["expected_rows"]:
        raise ValueError(
            f"Occurrence row count differs from scan index: {source}; "
            f"expected {job['expected_rows']}, got {source_rows}"
        )
    connection.execute("DELETE FROM hit_counts WHERE job_id=?", (job_id,))
    # Aggregate once per job. Older inputs can contain duplicate exact spans;
    # preserve the reporter's deduplication semantics in the count table too.
    connection.execute(
        """
        INSERT INTO hit_counts(job_id, idiom_key, file_id, occurrence_count)
        SELECT ?, idiom_key, file_id, COUNT(*) FROM (
            SELECT idiom_key, file_id,
                CASE WHEN start_byte IS NOT NULL AND end_byte IS NOT NULL
                    THEN 'bytes' ELSE 'coordinates' END AS span_kind,
                CASE WHEN start_byte IS NOT NULL AND end_byte IS NOT NULL
                    THEN start_byte ELSE COALESCE(line_start, 0) END AS s1,
                CASE WHEN start_byte IS NOT NULL AND end_byte IS NOT NULL
                    THEN end_byte ELSE COALESCE(col_start, 0) END AS s2,
                CASE WHEN start_byte IS NOT NULL AND end_byte IS NOT NULL
                    THEN 0 ELSE COALESCE(line_end, 0) END AS s3,
                CASE WHEN start_byte IS NOT NULL AND end_byte IS NOT NULL
                    THEN 0 ELSE COALESCE(col_end, 0) END AS s4
            FROM occurrences WHERE job_id=?
            GROUP BY idiom_key, file_id, span_kind, s1, s2, s3, s4
        ) GROUP BY idiom_key, file_id
        """,
        (job_id, job_id),
    )
    return source_rows, inserted_rows, source_bytes


def build_occurrence_store(
    output: Path | str,
    database: Path | str | None = None,
    *,
    force: bool = False,
    batch_size: int = _INSERT_FIELDS,
    progress: bool | Callable[[str], None] = True,
) -> dict:
    """Build, verify, or incrementally resume the active occurrence database.

    ``output`` is an experiment directory containing ``scan_index.json``.
    ``database`` defaults to ``output/occurrence_store.sqlite3``.  Memory use is
    bounded by ``batch_size`` plus small idiom/signature dictionaries.  A
    transaction is committed per scan job, making interruption resumable.

    The returned manifest reports how many jobs were imported or reused.  The
    function always re-hashes every active occurrence artifact before marking
    the store complete, including jobs already present in the database.
    """
    output = Path(output).resolve()
    index_path = output / "scan_index.json"
    if not index_path.is_file():
        raise FileNotFoundError(f"Scan index does not exist: {index_path}")
    if isinstance(batch_size, bool) or batch_size <= 0:
        raise ValueError("batch_size must be a positive integer")
    database = (
        Path(database).resolve()
        if database is not None
        else output / DEFAULT_DATABASE_NAME
    )
    database.parent.mkdir(parents=True, exist_ok=True)
    scan_index_sha256, _ = _stream_sha256(index_path)
    index = read_json(index_path)
    if not isinstance(index, dict) or not isinstance(index.get("jobs", []), list):
        raise ValueError(f"Invalid scan index: {index_path}")
    jobs = _active_jobs(output, index)
    identity = _identity(index, jobs)
    rebuilt = bool(force)
    if force or not _compatible_database(database):
        if database.exists():
            rebuilt = True
            _emit(progress, f"Rebuilding incompatible occurrence store: {database}")
        _remove_database(database)
    connection = _connect_write(database)
    imported = verified = removed = 0
    try:
        connection.executescript(_SCHEMA)
        _set_metadata(
            connection,
            schema_version=SCHEMA_VERSION,
            build_state="building",
            requested_identity_sha256=identity,
            scan_index_sha256=scan_index_sha256,
            updated_at=_now_utc(),
        )
        connection.commit()
        active_keys = {(job["ruleset_id"], job["snapshot_id"]) for job in jobs}
        existing_rows = list(
            connection.execute("SELECT job_id, ruleset_id, snapshot_id FROM jobs")
        )
        obsolete = [
            int(row["job_id"])
            for row in existing_rows
            if (row["ruleset_id"], row["snapshot_id"]) not in active_keys
        ]
        if obsolete:
            _drop_secondary_indexes(connection)
            connection.executemany(
                "DELETE FROM jobs WHERE job_id=?", [(job_id,) for job_id in obsolete]
            )
            removed = len(obsolete)
            connection.commit()
        existing = {
            (row["ruleset_id"], row["snapshot_id"]): row
            for row in connection.execute("SELECT * FROM jobs")
        }
        pending = []
        reusable = {}
        for job in jobs:
            saved = existing.get((job["ruleset_id"], job["snapshot_id"]))
            if (
                saved is not None
                and saved["state"] == "complete"
                and saved["artifact_sha256"] == job["artifact_sha256"]
                and (
                    job["expected_rows"] is None
                    or saved["source_rows"] == job["expected_rows"]
                )
            ):
                reusable[(job["ruleset_id"], job["snapshot_id"])] = saved
            else:
                pending.append(job)
        if pending:
            _drop_secondary_indexes(connection)
            connection.commit()
        total = len(jobs)
        for position, job in enumerate(jobs, 1):
            label = (
                f"[occurrence store {position}/{total}] "
                f"{job['ruleset_id']}/{job['snapshot_id']}"
            )
            saved = reusable.get((job["ruleset_id"], job["snapshot_id"]))
            if saved is not None:
                _emit(progress, f"{label}: verify")
                actual, source_bytes = _stream_sha256(Path(job["source_path"]))
                if actual != job["artifact_sha256"]:
                    raise ValueError(
                        f"Occurrence artifact hash mismatch: {job['source_path']}; "
                        f"expected {job['artifact_sha256']}, got {actual}"
                    )
                stored = connection.execute(
                    "SELECT COUNT(*) FROM occurrences WHERE job_id=?",
                    (saved["job_id"],),
                ).fetchone()[0]
                if stored != saved["stored_rows"]:
                    raise ValueError(
                        f"Stored occurrence count mismatch for "
                        f"{job['ruleset_id']}/{job['snapshot_id']}"
                    )
                job_id = _upsert_job(connection, job, "complete")
                connection.execute(
                    "UPDATE jobs SET source_bytes=? WHERE job_id=?",
                    (source_bytes, job_id),
                )
                connection.commit()
                verified += 1
                continue
            _emit(progress, f"{label}: import")
            job_id = _upsert_job(connection, job, "loading")
            connection.commit()
            try:
                connection.execute("BEGIN IMMEDIATE")
                source_rows, stored_rows, source_bytes = _import_job(
                    connection, job, job_id, batch_size, progress, label
                )
                connection.execute(
                    """
                    UPDATE jobs
                    SET source_bytes=?, source_rows=?, stored_rows=?, state='complete'
                    WHERE job_id=?
                    """,
                    (source_bytes, source_rows, stored_rows, job_id),
                )
                connection.commit()
            except BaseException:
                connection.rollback()
                raise
            imported += 1
            _emit(progress, f"{label}: {stored_rows:,} rows complete")
            connection.execute("PRAGMA wal_checkpoint(PASSIVE)")
        # Dimension rows are small. Retaining unused ones on incremental builds
        # avoids expensive anti-joins over tens of millions of occurrences.
        _create_secondary_indexes(connection, progress)
        occurrence_rows = int(
            connection.execute("SELECT COUNT(*) FROM occurrences").fetchone()[0]
        )
        source_bytes = int(
            connection.execute(
                "SELECT COALESCE(SUM(source_bytes), 0) FROM jobs"
            ).fetchone()[0]
        )
        completed_at = _now_utc()
        _set_metadata(
            connection,
            schema_version=SCHEMA_VERSION,
            build_state="complete",
            identity_sha256=identity,
            requested_identity_sha256=identity,
            scan_index_sha256=scan_index_sha256,
            source_jobs=len(jobs),
            occurrence_rows=occurrence_rows,
            source_bytes=source_bytes,
            completed_at=completed_at,
            updated_at=completed_at,
        )
        connection.commit()
        connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        return {
            "schema_version": SCHEMA_VERSION,
            "database": str(database),
            "identity_sha256": identity,
            "scan_index_sha256": scan_index_sha256,
            "jobs": len(jobs),
            "occurrence_rows": occurrence_rows,
            "source_bytes": source_bytes,
            "imported_jobs": imported,
            "verified_jobs": verified,
            "removed_jobs": removed,
            "rebuilt": rebuilt,
            "completed_at": completed_at,
        }
    except BaseException:
        try:
            _set_metadata(connection, build_state="failed", updated_at=_now_utc())
            connection.commit()
        except sqlite3.DatabaseError:
            pass
        raise
    finally:
        connection.close()


_ROW_FIELDS = (
    "ruleset_id",
    "run_id",
    "model_id",
    "python_version",
    "snapshot_id",
    "repo",
    "commit_sha",
    "file_path",
    "content_sha256",
    "idiom_id",
    "pep",
    "line_start",
    "line_end",
    "col_start",
    "col_end",
    "start_byte",
    "end_byte",
    "matched_sha256",
    "rule_ids_json",
    "form_statuses_json",
    "target_complete",
)


def _span_key(row: dict) -> tuple:
    if row.get("start_byte") is not None and row.get("end_byte") is not None:
        return ("bytes", row["start_byte"], row["end_byte"])
    return (
        "coordinates",
        row.get("line_start"),
        row.get("col_start"),
        row.get("line_end"),
        row.get("col_end"),
    )


def _decode_row(row: sqlite3.Row) -> dict:
    value = {field: row[field] for field in _ROW_FIELDS}
    value["rule_ids"] = json.loads(value.pop("rule_ids_json"))
    value["form_statuses"] = json.loads(value.pop("form_statuses_json"))
    if value["target_complete"] is not None:
        value["target_complete"] = bool(value["target_complete"])
    return value


class OccurrenceStore:
    """Read-only query facade over a completed occurrence database.

    Instances own their SQLite connection and support ``with``.  The public
    ``connection`` attribute is available for specialized aggregate SQL.  Do
    not close it separately from the store.
    """

    def __init__(self, database: Path | str):
        self.path = Path(database).resolve()
        if not self.path.is_file():
            raise FileNotFoundError(f"Occurrence store does not exist: {self.path}")
        uri = f"{self.path.as_uri()}?mode=ro"
        self.connection = sqlite3.connect(uri, uri=True, timeout=60)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA temp_store=FILE")
        self.connection.execute("PRAGMA cache_size=-65536")
        metadata = _metadata(self.connection)
        if metadata.get("schema_version") != str(SCHEMA_VERSION):
            self.close()
            raise ValueError(f"Incompatible occurrence store schema: {self.path}")
        if metadata.get("build_state") != "complete":
            state = metadata.get("build_state", "unknown")
            self.close()
            raise ValueError(f"Occurrence store is not complete ({state}): {self.path}")

    def __enter__(self) -> OccurrenceStore:
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        self.close()

    def close(self) -> None:
        connection = getattr(self, "connection", None)
        if connection is not None:
            connection.close()
            self.connection = None

    def manifest(self) -> dict[str, str]:
        if self.connection is None:
            raise RuntimeError("Occurrence store is closed")
        return _metadata(self.connection)

    def _base_query(self) -> str:
        return "SELECT " + ", ".join(_ROW_FIELDS) + " FROM occurrence_rows"

    def iter_hits(
        self,
        ruleset_id: str,
        snapshot_id: str,
        idiom_id: str,
        domain: Set[str] | None = None,
        *,
        ordered: bool = True,
    ) -> Iterator[dict]:
        """Yield report-compatible detections for one ruleset/snapshot/idiom.

        ``domain`` is filtered in Python, so sets with tens of thousands of file
        paths do not hit SQLite's bind-parameter limit.  Ordered iteration is
        deterministic and defensively pools old exact-duplicate rows.
        """
        if self.connection is None:
            raise RuntimeError("Occurrence store is closed")
        if domain is not None and not domain:
            return
        sql = self._base_query() + (
            " WHERE ruleset_id=? AND snapshot_id=? AND idiom_id=?"
        )
        if ordered:
            sql += (
                " ORDER BY file_path, "
                "CASE WHEN start_byte IS NOT NULL AND end_byte IS NOT NULL THEN 0 ELSE 1 END, "
                "CASE WHEN start_byte IS NOT NULL AND end_byte IS NOT NULL THEN start_byte ELSE COALESCE(line_start,0) END, "
                "CASE WHEN start_byte IS NOT NULL AND end_byte IS NOT NULL THEN end_byte ELSE COALESCE(col_start,0) END, "
                "CASE WHEN start_byte IS NOT NULL AND end_byte IS NOT NULL THEN 0 ELSE COALESCE(line_end,0) END, "
                "CASE WHEN start_byte IS NOT NULL AND end_byte IS NOT NULL THEN 0 ELSE COALESCE(col_end,0) END, "
                "occurrence_id"
            )
        # occurrence_id is intentionally not exposed by the facade, but is used
        # by the view/order to make ties deterministic.
        cursor = self.connection.execute(sql, (ruleset_id, snapshot_id, idiom_id))
        pending = None
        for raw in cursor:
            row = _decode_row(raw)
            if domain is not None and row["file_path"] not in domain:
                continue
            if not ordered:
                yield row
                continue
            key = (row["file_path"], row["idiom_id"], _span_key(row))
            if pending is None:
                pending = (key, row)
            elif pending[0] == key:
                previous = pending[1]
                previous["rule_ids"] = sorted(
                    set(previous["rule_ids"]) | set(row["rule_ids"])
                )
                previous["form_statuses"] = sorted(
                    set(previous["form_statuses"]) | set(row["form_statuses"])
                )
                if previous.get("target_complete") is not None:
                    previous["target_complete"] = bool(
                        previous["target_complete"] and row.get("target_complete", True)
                    )
            else:
                yield pending[1]
                pending = (key, row)
        if pending is not None:
            yield pending[1]

    def count_hits(
        self,
        ruleset_id: str,
        snapshot_id: str,
        idiom_id: str,
        domain: Set[str] | None = None,
    ) -> int:
        """Count exact-span-deduplicated hits in an optional file domain."""
        return sum(
            count
            for _, count in self.file_counts(ruleset_id, snapshot_id, idiom_id, domain)
        )

    def file_counts(self, ruleset_id, snapshot_id, idiom_id, domain=None):
        """Stream small per-file summaries without decoding occurrence rows."""
        if self.connection is None:
            raise RuntimeError("Occurrence store is closed")
        if domain is not None and not domain:
            return
        for row in self.connection.execute(
            """
            SELECT f.file_path, h.occurrence_count
            FROM jobs AS j
            JOIN hit_counts AS h ON h.job_id=j.job_id
            JOIN idioms AS i ON i.idiom_key=h.idiom_key
            JOIN source_files AS f ON f.file_id=h.file_id
            WHERE j.state='complete' AND j.ruleset_id=? AND j.snapshot_id=? AND i.idiom_id=?
            """,
            (ruleset_id, snapshot_id, idiom_id),
        ):
            if domain is None or row[0] in domain:
                yield row[0], int(row[1])

    def hit_files(
        self,
        ruleset_id: str,
        snapshot_id: str,
        idiom_id: str,
        domain: Set[str] | None = None,
    ) -> set[str]:
        """Return file paths with one or more hits in the requested domain."""
        return {
            path
            for path, _ in self.file_counts(ruleset_id, snapshot_id, idiom_id, domain)
        }

    def occurrence_count(self, ruleset_id: str, snapshot_id: str) -> int:
        """Return exact-span-deduplicated occurrence count for one job."""
        if self.connection is None:
            raise RuntimeError("Occurrence store is closed")
        row = self.connection.execute(
            """
            SELECT COALESCE(SUM(h.occurrence_count),0)
            FROM hit_counts AS h
            JOIN jobs AS j ON j.job_id=h.job_id
            WHERE j.state='complete' AND j.ruleset_id=? AND j.snapshot_id=?
            """,
            (ruleset_id, snapshot_id),
        ).fetchone()
        return int(row[0])
