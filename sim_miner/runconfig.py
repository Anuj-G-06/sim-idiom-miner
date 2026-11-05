"""Run configuration: defaults here, overrides in config.yaml, then the CLI.

Thresholds used to live as module constants and argparse defaults, which
made them invisible as a set and awkward to tune — you had to edit Python
to change a star floor. Several turned out to be values nobody had chosen,
and they survived precisely because nobody could see them: a per-file
history cap of 20 that discarded 92% of an active file's commits, a
parse-failure threshold that never once fired.

The benchmark is meant to evolve. A threshold that cannot be changed
without editing code is a threshold nobody revisits.

    DEFAULTS            the built-in values, each with a reason in config.yaml
    load_config(path)   defaults, with config.yaml merged over them
    merge(base, over)   one layer over another; None means "no opinion"

Precedence is CLI > config.yaml > DEFAULTS, so a published result can name
the config file that produced it and a one-off run can still override a
single value.
"""

from __future__ import annotations

import copy
from pathlib import Path

import yaml

DEFAULTS: dict = {
    "frame": {
        "language": "Python",
        "exclude_forks": True,
        # Bands exist because GitHub returns at most 1,000 results for any
        # one query against 23,008 matching repositories.
        "star_bands": [[500, 999], [1000, 2499], [2500, 9999], [10000, None]],
        "per_band": 110,
        # Random, not top-starred: the most-starred N of a band skews old,
        # age skews toward conservative interpreter floors, and those hide
        # the recent PEPs this benchmark measures.
        "sample": "random",
        "seed": 20260927,
    },
    "gates": {
        # No star check here: the frame query already filters per band, so
        # re-testing it was redundant. Star bands live under `frame`.
        "min_committers": 2,  # reaper: single-author skews to scripts
        # Optional, OFF since 4 November 2026 (run 2): the user found it serves
        # no question the study asks. Run 1 applied 30 (reaper, TypyBench).
        "min_py_files": None,
        "exclude_archived": False,  # archived code was still written
        "exclude_mirrors": True,
        "exclude_templates": True,
        "require_packaging_manifest": True,
        # OFF: the reference design means no mined licence propagates, so
        # the original reason is gone. Still recorded per repo.
        "require_license": False,
        "license_allowlist": [
            "MIT",
            "Apache-2.0",
            "BSD-2-Clause",
            "BSD-3-Clause",
            "ISC",
            "PSF-2.0",
        ],
        "max_notebook_share": None,  # OFF
    },
    "measure": {
        "at_head": False,  # true is faster and wrong for temporal work
        "classify_tests": True,  # kept and marked, never dropped
        "vendored_patterns": [
            "vendor",
            "_vendor",
            "third_party",
            "thirdparty",
            "site-packages",
            "node_modules",
        ],
        "generated_patterns": [
            "_pb2.py",
            "_pb2_grpc.py",
            "migrations/",
            "ui_*.py",
            ".pb.py",
        ],
    },
    "rank": {
        "terms": ["volume", "density", "documentation"],
        "target_corpus_size": 50,
    },
    "detect": {
        "peps": None,  # null = every rule found
    },
}


def merge(base: dict, over: dict | None) -> dict:
    """Deep-merge `over` onto `base`. A None VALUE means "no opinion".

    argparse hands None for every flag the user did not pass, so without
    that rule a single `--min-stars` would blank every other setting.
    """
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = merge(out[k], v)
        elif v is not None:
            out[k] = v
    return out


def load_config(path: Path | str | None = None) -> dict:
    """DEFAULTS, with a YAML file merged over them. Missing file is fine."""
    if path is None:
        path = Path(__file__).resolve().parent.parent / "config.yaml"
    path = Path(path)
    if not path.exists():
        return copy.deepcopy(DEFAULTS)
    loaded = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return merge(DEFAULTS, loaded)
