"""Stage 2 — hard gates. Pass/fail only; no scoring happens here.

A candidate must clear EVERY gate. Each rejection records which gate and why,
because standing rule 5 ("report what the filters throw away") is a funnel
report and the funnel is just these counts.

Order matters only for which reason gets reported first; the cheapest and most
decisive checks run earliest.

See ../criterion-v1.yaml `gates`.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Candidate:
    """Metadata from stage 2. One API call per candidate, no clone."""
    full_name: str
    stars: int
    is_fork: bool
    is_archived: bool
    is_mirror: bool
    is_template: bool
    py_files: int
    committers: int
    license_spdx: str | None
    has_packaging_manifest: bool
    notebook_share: float


@dataclass(frozen=True)
class Verdict:
    passed: bool
    failed_gate: str | None = None
    reason: str = ""


DEFAULTS = {
    "stars_min": 500,          # already applied in the frame; here as an assertion
    "exclude_forks": True,
    "exclude_mirrors": True,
    "exclude_templates": True,
    "keep_archived": True,     # a temporal study wants finished history
    "committers_min": 2,       # Nagappan, minus his 12-month recency clause
    "py_files_min": 30,
    "require_license": True,
    "license_allowlist": ("MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause",
                          "ISC", "PSF-2.0"),
    "require_packaging_manifest": True,
    "notebook_share_max": 0.5,
}


def apply_gates(c: Candidate, cfg: dict) -> Verdict:
    def fail(gate: str, reason: str) -> Verdict:
        return Verdict(False, gate, reason)

    if c.stars < cfg["stars_min"]:
        return fail("stars_min", f"{c.stars} stars < {cfg['stars_min']}")
    if cfg["exclude_forks"] and c.is_fork:
        return fail("exclude_forks", "is a fork")
    if cfg["exclude_mirrors"] and c.is_mirror:
        return fail("exclude_mirrors", "is a mirror")
    if cfg["exclude_templates"] and c.is_template:
        return fail("exclude_templates", "is a template repository")
    if not cfg["keep_archived"] and c.is_archived:
        return fail("keep_archived", "is archived")
    if c.committers < cfg["committers_min"]:
        return fail("committers_min",
                    f"{c.committers} committers < {cfg['committers_min']}")
    if c.py_files < cfg["py_files_min"]:
        return fail("py_files_min", f"{c.py_files} .py files < {cfg['py_files_min']}")
    if cfg["require_license"] and not c.license_spdx:
        return fail("require_license", "no licence detected")
    if c.license_spdx and c.license_spdx not in cfg["license_allowlist"]:
        return fail("license_allowlist", f"licence {c.license_spdx} not in allowlist")
    if cfg["require_packaging_manifest"] and not c.has_packaging_manifest:
        return fail("require_packaging_manifest",
                    "no pyproject.toml / setup.py / setup.cfg at the root")
    if c.notebook_share > cfg["notebook_share_max"]:
        return fail("notebook_share_max",
                    f"notebooks are {c.notebook_share:.0%} of the tree")
    return Verdict(True)
