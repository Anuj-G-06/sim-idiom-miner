"""Benchmark instance schema — the contract the auto-miner must produce.

One `BenchmarkInstance` = one mined idiom occurrence. Flat, with two small
nested models where the fields only make sense together (a code file, a repo).

Two cuts:
  * paired   — legacy + modern file both present -> migration tasks
  * unpaired — modern file only                  -> detection / generation tasks

Export the JSON Schema with:  python -m benchmark.schema
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, model_validator


class CodeFile(BaseModel):
    """One side of an instance: the full file plus where the idiom lives."""
    path: str
    content: str
    line_start: int = Field(ge=1)
    line_end: int = Field(ge=1)

class Repo(BaseModel):
    full_name: str
    url: str
    commit_sha: str
    stars: int = 0
    license_spdx: str
    python_floor: str | None = None

class BenchmarkInstance(BaseModel):
    instance_id: UUID = Field(default_factory=uuid4)
    snapshot_id: str
    split: Literal["dev", "test"]
    cut: Literal["paired", "unpaired"]
    language: Literal["python", "java"] = "python"
    idiom_id: str
    pep: int
    bucket: str
    idiom_kind: Literal["static", "runtime"]
    introduced_in: str
    repo: Repo
    idiomatic: CodeFile
    non_idiomatic: CodeFile | None = None
    pair_source: Literal["migration_commit", "down_transform", None] = None
    detector: Literal["ast", "linter", "runtime_probe"]
    detector_rule: str = ""
    confidence: Literal["high", "medium", "low"] = "high"
    authored_at: datetime

    ai_coauthored: bool | None = None
    parses: bool = True
    tests_pass: bool | None = None

    @model_validator(mode="after")
    def _paired_consistency(self) -> "BenchmarkInstance":
        has_pair = self.non_idiomatic is not None and self.pair_source is not None
        if (self.cut == "paired") != has_pair:
            raise ValueError("paired instances need non_idiomatic + pair_source; "
                             "unpaired instances must have neither")
        return self


if __name__ == "__main__":
    import json
    print(json.dumps(BenchmarkInstance.model_json_schema(), indent=2))
