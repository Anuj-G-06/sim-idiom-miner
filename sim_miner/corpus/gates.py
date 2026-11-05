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


def gate_config(run_cfg: dict) -> dict:
    """The `gates` section of a run config, as a flat dict.

    One source of truth. A second defaults dict here meant config.yaml was
    decoration -- editing it changed nothing -- which is how a per-file
    history cap and a parse threshold that never fired survived unnoticed.
    """
    from ..runconfig import DEFAULTS  # noqa: PLC0415

    return dict(DEFAULTS["gates"], **(run_cfg.get("gates") or {}))


def apply_gates(c: Candidate, cfg: dict) -> Verdict:
    def fail(gate: str, reason: str) -> Verdict:
        return Verdict(False, gate, reason)

    # No star check: the frame query already filters per band, so a repo
    # only reaches here by passing it.
    if cfg.get("exclude_forks", True) and c.is_fork:
        return fail("exclude_forks", "is a fork")
    if cfg["exclude_mirrors"] and c.is_mirror:
        return fail("exclude_mirrors", "is a mirror")
    if cfg["exclude_templates"] and c.is_template:
        return fail("exclude_templates", "is a template repository")
    if cfg["exclude_archived"] and c.is_archived:
        return fail("exclude_archived", "is archived")
    if c.committers < cfg["min_committers"]:
        return fail(
            "min_committers", f"{c.committers} committers < {cfg['min_committers']}"
        )
    floor = cfg.get("min_py_files")  # optional: None turns it off
    if floor is not None and c.py_files < floor:
        return fail("min_py_files", f"{c.py_files} .py files < {floor}")
    # The allowlist is part of requiring a licence, not a separate gate.
    # Checking it independently removed a further 45 repositories for a
    # decision nobody had made twice.
    if cfg["require_license"]:
        if not c.license_spdx:
            return fail("require_license", "no licence detected")
        if c.license_spdx not in cfg["license_allowlist"]:
            return fail(
                "license_allowlist", f"licence {c.license_spdx} not in allowlist"
            )
    if cfg["require_packaging_manifest"] and not c.has_packaging_manifest:
        return fail(
            "require_packaging_manifest",
            "no pyproject.toml / setup.py / setup.cfg at the root",
        )
    cap = cfg.get("max_notebook_share")
    if cap is not None and c.notebook_share > cap:
        return fail(
            "max_notebook_share", f"notebooks are {c.notebook_share:.0%} of the tree"
        )
    return Verdict(True)
