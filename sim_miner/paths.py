"""Every data path in one place, on the Cookiecutter Data Science layout.

Outputs used to land wherever a CLI happened to be run from: five JSONL
files beside the miner package, eighteen more in an ad-hoc `e2e/`, CSVs in
a third directory, reference data in a fourth. Nothing said which of those
was an input, an intermediate, or the thing you were meant to consume.

The convention is the standard one -- external / raw / interim / processed
(cookiecutter-data-science.drivendata.org) -- with raw treated as
IMMUTABLE: read it, copy it, never edit it in place.

    data/
      external/    not ours. The PEP registry pinned to an upstream SHA,
                   Python release dates, the idiom allowlist. Committed,
                   small, hand-reviewed.
      raw/         what the pipeline pulled, unchanged: the GitHub search
                   and gate results, and the funnel that explains them.
      interim/     transformed, not yet the answer: the repo / commit /
                   file tables, and the raw detection hits.
      processed/   the canonical dataset, and the CSV views of it. This is
                   what someone else consumes.

`external/repos/` is the clone cache and lives OUTSIDE the repository:
7 GB of third-party history, rebuildable from a URL, and a clone of this
project should not drag it along. SIM_CACHE overrides it, SIM_DATA moves
the whole tree.
"""
from __future__ import annotations

import os
from pathlib import Path

# sim_miner/paths.py -> sim_miner/ -> the repo root
REPO = Path(__file__).resolve().parent.parent

DATA = Path(os.environ.get("SIM_DATA") or (REPO / "data"))

EXTERNAL = DATA / "external"
RAW = DATA / "raw"
INTERIM = DATA / "interim"
PROCESSED = DATA / "processed"

# ---- external: third-party inputs, committed and immutable --------------
PEP_REGISTRY = EXTERNAL / "pep_registry.json"
IDIOM_SET = EXTERNAL / "idiom_set.json"
PYTHON_RELEASES = EXTERNAL / "python_releases.json"

# ---- raw: pulled, unchanged ---------------------------------------------
CANDIDATES = RAW / "candidates.jsonl"
FUNNEL = RAW / "funnel.json"

# ---- interim: transformed ------------------------------------------------
REPOS = INTERIM / "repos.jsonl"
REPO_COMMITS = INTERIM / "repo_commits.jsonl"
FILES = INTERIM / "files.jsonl"
INSTANCES = INTERIM / "instances.jsonl"

# ---- processed: the dataset ----------------------------------------------
CORPUS = PROCESSED / "corpus.jsonl"
BENCHMARK_ROWS = PROCESSED / "benchmark.jsonl"
SPLITS = PROCESSED / "splits"

# ---- not data --------------------------------------------------------------
RULES = REPO / "sim_miner" / "rules" / "static"
CACHE = Path(os.environ.get("SIM_CACHE") or (REPO.parent / "_cache" / "sim-corpus"))

_WRITABLE = (RAW, INTERIM, PROCESSED, SPLITS)


def ensure() -> None:
    """Create the output directories. Safe to call repeatedly."""
    for d in _WRITABLE:
        d.mkdir(parents=True, exist_ok=True)


def instance_id(repo: str, commit_sha: str, file_path: str,
                line_start: int, col_start: int, idiom_id: str) -> str:
    """A stable, readable key for one benchmark row.

    Deterministic, not a UUID: the same occurrence must get the same id on
    every run, or results from two runs cannot be compared and a fix cannot
    be shown to have changed one row rather than all of them. SWE-bench
    takes the same approach with `repo_owner__repo_name-PR-number`.

    Line AND column, because 18.5% of rows share a (file, line, idiom)
    slot with another match -- one line held twelve.
    """
    return "%s__%s__%s__%s__L%dC%d" % (
        repo.replace("/", "__"), commit_sha[:10],
        file_path.replace("/", "_").removesuffix(".py"),
        idiom_id, line_start, col_start)
