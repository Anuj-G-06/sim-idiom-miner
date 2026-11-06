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

`external/repos/` is the clone cache: third-party history, which is what
`external/` is for. Gitignored -- about 90 MB a repository, ~7 GB for a
79-repo corpus -- but kept inside `data/` so everything a run touches is
in one place. Point SIM_CACHE elsewhere if that disk is small, or if a
backup tool would try to sync it.

Two things make 79 nested git repositories safe to keep here, and both
were learned the hard way:

  * each clone is marked `core.bare`, so `git status` inside one refuses
    rather than reporting every tracked file as deleted. Without it the
    editor summed 28,592 phantom deletions across the cache.
  * the ignore rule ends in a slash, so git does not descend. Measured:
    `git status` is 0.030s with the cache outside and 0.035s with it in.

Configuration comes from `.env` (see sim_miner/config.py); the real
environment wins over the file, so CI can inject secrets.
"""

from __future__ import annotations

import os
from pathlib import Path

from .config import load_env

# .env before any path is resolved, so SIM_DATA and SIM_CACHE set there
# take effect. It never overwrites a variable already in the environment.
load_env(Path(__file__).resolve().parent.parent)

# sim_miner/paths.py -> sim_miner/ -> the repo root
REPO = Path(__file__).resolve().parent.parent
# The mining criterion; its `ai:` block is criterion B6 (docs/09).
CRITERION = REPO / "criterion-v1.yaml"

DATA = Path(os.environ.get("SIM_DATA") or (REPO / "data"))

EXTERNAL = DATA / "external"
RAW = DATA / "raw"
INTERIM = DATA / "interim"
PROCESSED = DATA / "processed"

# ---- external: third-party inputs, committed and immutable --------------
PEP_REGISTRY = EXTERNAL / "pep_registry.json"
IDIOM_SET = EXTERNAL / "idiom_set.json"
PYTHON_RELEASES = EXTERNAL / "python_releases.json"
# The commit each candidate is measured at, written by `sim manifest`.
MANIFEST = EXTERNAL / "corpus-manifest.jsonl"

# ---- raw: pulled, unchanged ---------------------------------------------
CANDIDATES = RAW / "candidates.jsonl"
FUNNEL = RAW / "funnel.json"

# ---- interim: transformed ------------------------------------------------
REPOS = INTERIM / "repos.jsonl"
REPO_COMMITS = INTERIM / "repo_commits.jsonl"
# The commits each main-line merge brought in, for criterion B6 (docs/09).
MERGED_COMMITS = INTERIM / "merged_commits.jsonl"
FILES = INTERIM / "files.jsonl"
FILE_REMOVALS = INTERIM / "file_removals.jsonl"
# Every rule of every run over every (file, commit): counts, not spans.
HITS = INTERIM / "hits.jsonl"

# ---- processed: the dataset ----------------------------------------------
CORPUS = PROCESSED / "corpus.jsonl"
# The dataset: every idiom occurrence, located and attributed. Pairing is
# an evaluation concern and produces its own output later.
DATASET = PROCESSED / "instances.jsonl"
# Spreadsheet views. `cli.cmd_export` has always passed this as --out-dir;
# it was never defined here, so `sim export` raised AttributeError.
CSV = PROCESSED / "csv"
# Run 1's analysis: per time, throughout, by month, and rule coverage.
PROFILE = PROCESSED / "profile"
SPLITS = PROCESSED / "splits"

# ---- benchmark assets, one tree per language, committed -------------------
LANGUAGE_DIR = REPO / "dataset" / "python"
IDIOMS_DIR = LANGUAGE_DIR / "idioms"  # static.json, dynamic.json
PYDOCS = LANGUAGE_DIR / "pydocs"  # examples mined from the docs
SYNTHETIC = LANGUAGE_DIR / "synthetic_tests"  # synthetic examples, per version
RULES = LANGUAGE_DIR / "rules"  # agent-written rules

# Third-party clones. Inside data/ by default so a run touches one tree.
CACHE = Path(os.environ.get("SIM_CACHE") or (EXTERNAL / "repos"))
# Where the tools that read files from disk (ast-grep, Ruff, pyupgrade, vermin) get their copies of
# file versions: one folder, so an antivirus exclusion can cover it (#64).
TMP = Path(os.environ.get("SIM_TMP") or (INTERIM / "tmp"))

_WRITABLE = (RAW, INTERIM, PROCESSED, SPLITS)


def ensure() -> None:
    """Create the output directories. Safe to call repeatedly."""
    for d in _WRITABLE:
        d.mkdir(parents=True, exist_ok=True)


def instance_id(
    repo: str,
    commit_sha: str,
    file_path: str,
    line_start: int,
    col_start: int,
    idiom_id: str,
) -> str:
    """A stable, readable key for one benchmark row.

    Deterministic, not a UUID: the same occurrence must get the same id on
    every run, or results from two runs cannot be compared and a fix cannot
    be shown to have changed one row rather than all of them. SWE-bench
    takes the same approach with `repo_owner__repo_name-PR-number`.

    Line AND column, because 18.5% of rows share a (file, line, idiom)
    slot with another match -- one line held twelve.
    """
    return "%s__%s__%s__%s__L%dC%d" % (
        repo.replace("/", "__"),
        commit_sha[:10],
        file_path.replace("/", "_").removesuffix(".py"),
        idiom_id,
        line_start,
        col_start,
    )
