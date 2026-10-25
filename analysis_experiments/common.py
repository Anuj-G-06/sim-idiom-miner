"""Small, dependency-free artifact helpers shared by the experiment stages."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_json(path: Path | str):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def read_jsonl(path: Path | str) -> list[dict]:
    rows = []
    for number, line in enumerate(
        Path(path).read_text(encoding="utf-8").splitlines(), 1
    ):
        if line.strip():
            value = json.loads(line)
            if not isinstance(value, dict):
                raise ValueError(f"{path}:{number}: expected a JSON object")
            rows.append(value)
    return rows


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def hash_json(value) -> str:
    return sha256_bytes(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode()
    )


def version_key(value: str) -> tuple[int, ...]:
    return tuple(int(part) for part in str(value).split("."))


def _replace(path: Path | str, writer) -> None:
    """Publish completed artifacts atomically; interrupted writes stay invisible."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=path.parent,
            prefix=f".{path.name}.",
            delete=False,
        ) as handle:
            temporary = Path(handle.name)
            writer(handle)
        os.replace(temporary, path)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def write_json(path: Path | str, value) -> None:
    _replace(
        path,
        lambda handle: handle.write(
            json.dumps(value, indent=2, ensure_ascii=False, default=str) + "\n"
        ),
    )


def write_text(path: Path | str, value: str) -> None:
    _replace(path, lambda handle: handle.write(value))


def write_jsonl(path: Path | str, rows: Iterable[dict]) -> None:
    def write(handle):
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")

    _replace(path, write)


def write_csv(
    path: Path | str, rows: Iterable[dict], fieldnames: Iterable[str] | None = None
) -> None:
    # Callers that provide a schema may pass a generator containing millions of
    # rows.  Do not materialize it merely to write the file.  Schema inference
    # still requires buffering because the union of keys is not known up front.
    if fieldnames is None:
        rows = list(rows)
        fields = list(dict.fromkeys(k for row in rows for k in row))
    else:
        fields = list(fieldnames)
    if not fields:
        fields = ["status"]

    def write(handle):
        writer = csv.DictWriter(
            handle, fieldnames=fields, extrasaction="ignore", lineterminator="\n"
        )
        writer.writeheader()
        for row in rows:
            writer.writerow(_csv_values(row))

    _replace(path, write)


def _csv_values(row: dict) -> dict:
    return {
        key: (
            json.dumps(value, ensure_ascii=False, sort_keys=True)
            if isinstance(value, (list, dict, tuple))
            else value
        )
        for key, value in row.items()
    }


@contextmanager
def atomic_csv_writer(path: Path | str, fieldnames: Iterable[str]):
    """Yield a one-row-at-a-time writer and atomically publish on success."""
    path = Path(path)
    fields = list(fieldnames) or ["status"]
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=path.parent,
            prefix=f".{path.name}.",
            delete=False,
        ) as handle:
            temporary = Path(handle.name)
            writer = csv.DictWriter(
                handle, fieldnames=fields, extrasaction="ignore", lineterminator="\n"
            )
            writer.writeheader()
            yield lambda row: writer.writerow(_csv_values(row))
        os.replace(temporary, path)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()
