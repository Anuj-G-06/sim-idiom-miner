"""Deterministic, idiom-independent sampling from the candidate frame."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from .common import (
    hash_json,
    now_utc,
    read_json,
    read_jsonl,
    write_csv,
    write_json,
    write_jsonl,
)

STAR_BANDS = (
    ("below_500", 0, 499),
    ("500_999", 500, 999),
    ("1000_2499", 1000, 2499),
    ("2500_9999", 2500, 9999),
    ("10000_plus", 10000, None),
)
_OWNER = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?\Z")
_REPO = re.compile(r"[A-Za-z0-9_.-]{1,100}\Z")


def validate_repo_name(value: str) -> str:
    """Validate a GitHub owner/repository without accepting URL/path input."""
    if not isinstance(value, str) or value.count("/") != 1:
        raise ValueError(f"Expected GitHub owner/repository, got {value!r}")
    owner, repo = value.split("/")
    if not _OWNER.fullmatch(owner) or not _REPO.fullmatch(repo) or repo in {".", ".."}:
        raise ValueError(f"Invalid GitHub owner/repository: {value!r}")
    return value


def _band(stars: int | None) -> str:
    if stars is None:
        return "unknown"
    for label, low, high in STAR_BANDS:
        if stars >= low and (high is None or stars <= high):
            return label
    raise ValueError("Invalid stars")


def _priority(seed: int, name: str) -> str:
    return hashlib.sha256(f"{seed}\0{name.lower()}".encode()).hexdigest()


def select_repositories(
    candidates_path: Path, output: Path, count: int = 50, seed: int = 20260927
) -> list[dict]:
    """Sample equally across populated star bands, redistributing shortages.

    Selection is invariant to input row order and duplicate candidate rows.
    Existing output is an immutable experiment input: use another output root
    when changing the candidate frame, sample size, or seed.
    """
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise ValueError("count must be a positive integer")
    candidates: dict[str, dict] = {}
    raw_rows = list(read_jsonl(Path(candidates_path)))
    for raw in raw_rows:
        name = validate_repo_name(raw.get("full_name"))
        stars = raw.get("stars")
        if stars is not None and (
            isinstance(stars, bool) or not isinstance(stars, int) or stars < 0
        ):
            raise ValueError(f"{name}: stars must be a nonnegative integer or null")
        row = dict(raw, full_name=name, repo=name, star_band=_band(stars))
        key = name.lower()
        # GitHub names are case-insensitive. Canonicalize duplicate records by
        # content rather than whichever line happened to occur first.
        if key not in candidates or json.dumps(row, sort_keys=True) < json.dumps(
            candidates[key], sort_keys=True
        ):
            candidates[key] = row
    frame = sorted(candidates.values(), key=lambda row: row["full_name"].lower())
    if len(frame) < count:
        raise ValueError(
            f"Requested {count} repositories, but only {len(frame)} unique candidates are available"
        )
    groups: dict[str, list[dict]] = {}
    for row in frame:
        groups.setdefault(row["star_band"], []).append(row)
    band_order = [label for label, _, _ in STAR_BANDS] + ["unknown"]
    for rows in groups.values():
        rows.sort(
            key=lambda row: (
                _priority(seed, row["full_name"]),
                row["full_name"].lower(),
            )
        )
    selected: list[dict] = []
    offsets = {band: 0 for band in groups}
    # Round robin gives bands balanced quotas; exhausted bands surrender
    # their remaining allocation instead of causing an undersized sample.
    while len(selected) < count:
        for band in band_order:
            if band in groups and offsets[band] < len(groups[band]):
                source = groups[band][offsets[band]]
                offsets[band] += 1
                selected.append(dict(source, selection_rank=len(selected) + 1))
                if len(selected) == count:
                    break
    settings = {
        "schema_version": 1,
        "method": "seeded_balanced_star_bands_v1",
        "count": count,
        "seed": seed,
        "candidate_frame_sha256": hash_json(frame),
        "selected_sha256": hash_json(selected),
        "available_by_band": {
            band: len(groups[band]) for band in band_order if band in groups
        },
        "selected_by_band": {
            band: offsets[band] for band in band_order if band in groups
        },
        "unique_candidates": len(frame),
    }
    output = Path(output)
    manifest_path = output / "selection.json"
    selected_path = output / "repos_selected.jsonl"
    if manifest_path.exists():
        saved = read_json(manifest_path)
        if any(saved.get(key) != value for key, value in settings.items()):
            raise ValueError(
                "Selection is frozen; choose a different output directory for changed inputs/settings"
            )
        if selected_path.exists() and list(read_jsonl(selected_path)) != selected:
            raise ValueError(
                "Frozen repos_selected.jsonl differs from its selection manifest"
            )
    elif selected_path.exists() and list(read_jsonl(selected_path)) != selected:
        raise ValueError(
            "Refusing to overwrite an existing, different repository selection"
        )
    write_jsonl(selected_path, selected)
    write_csv(output / "repos_selected.csv", selected)
    if not manifest_path.exists():
        write_json(manifest_path, dict(settings, created_at=now_utc()))
    return selected
