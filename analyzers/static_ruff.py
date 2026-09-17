"""Ruff-backed detection.

Two distinct jobs, deliberately kept apart:

1. `detect_idioms()` runs ruff **--isolated** with only the rules the taxonomy
   maps to idioms. Isolated matters: the project's own `ignore` list suppresses
   474 of 578 findings, and an idiom census must see through that. These
   results feed the adoption numbers.

2. `project_violations()` runs ruff with the project's **own** pyproject config,
   answering a different question - "does this repo pass its own linter?" These
   feed the compliance sheet, not the idiom sheets.

Also collects `ruff format --check` drift, which nothing in the project's CI
currently enforces.
"""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from taxonomy.idioms import RUFF_RULE_TO_IDIOM, RUFF_SELECT

# ruff is not on PATH in this environment; the module entrypoint is.
RUFF = [sys.executable, "-m", "ruff"]
TARGET_VERSION = "py310"
LINE_LENGTH = "120"


@dataclass
class RuffFinding:
    file: str
    line_start: int
    line_end: int
    code: str
    message: str
    fixable: bool
    url: str


def _run(args: list[str], cwd: Path) -> tuple[int, str, str]:
    proc = subprocess.run(
        RUFF + args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace"
    )
    return proc.returncode, proc.stdout or "", proc.stderr or ""


def _parse_json(stdout: str, repo_root: Path) -> list[RuffFinding]:
    try:
        raw = json.loads(stdout) if stdout.strip() else []
    except json.JSONDecodeError:
        return []
    out: list[RuffFinding] = []
    for r in raw:
        try:
            rel = Path(r["filename"]).relative_to(repo_root).as_posix()
        except ValueError:
            rel = r["filename"]
        loc, end = r.get("location") or {}, r.get("end_location") or {}
        out.append(
            RuffFinding(
                file=rel,
                line_start=loc.get("row", 0),
                line_end=end.get("row", loc.get("row", 0)),
                code=r.get("code") or "",
                message=r.get("message") or "",
                fixable=bool(r.get("fix")),
                url=r.get("url") or "",
            )
        )
    return out


def ruff_version(cwd: Path) -> str:
    _, out, _ = _run(["--version"], cwd)
    return out.strip()


def _status_name(raw) -> str:
    """ruff encodes status as {"Stable": {"since": ...}} / {"Removed": {...}}."""
    if isinstance(raw, dict) and raw:
        return next(iter(raw))
    return str(raw or "")


def rule_metadata(cwd: Path) -> dict[str, dict]:
    """code -> {name, linter, summary, fix_availability, status} for all ~951 rules."""
    _, out, _ = _run(["rule", "--all", "--output-format", "json"], cwd)
    try:
        rules = json.loads(out)
    except json.JSONDecodeError:
        return {}
    return {
        r["code"]: {
            "name": r.get("name", ""),
            "linter": r.get("linter", ""),
            "summary": r.get("summary", ""),
            "fix_availability": r.get("fix_availability", ""),
            "status": _status_name(r.get("status")),
        }
        for r in rules
    }


def resolve_rules(repo_root: Path, wanted: tuple[str, ...] | None = None) -> tuple[list[str], list[str]]:
    """Split the taxonomy's rule codes into (known, unknown) for THIS ruff build.

    Ruff retires rules between releases - UP038 was removed in 0.13.0 - and a
    single unselectable code makes `ruff check --select` abort with exit 2,
    which would silently zero out the entire ruff-backed half of the detector.

    Removed rules are still LISTED by `ruff rule --all`, carrying status
    "Removed", so membership in the catalog is not sufficient - the status has
    to be checked too.
    """
    wanted = wanted if wanted is not None else RUFF_SELECT
    catalog = rule_metadata(repo_root)
    if not catalog:  # metadata unavailable; fall back to trying everything
        return list(wanted), []
    known: list[str] = []
    unknown: list[str] = []
    for code in wanted:
        rec = catalog.get(code)
        (known if rec and rec.get("status") != "Removed" else unknown).append(code)
    return known, unknown


def detect_idioms(repo_root: Path, subdirs: list[str]) -> tuple[list[dict], list[str]]:
    """Ruff-detected idiom instances, ignoring project suppressions.

    Returns (instances, unsupported_rule_codes).
    """
    targets = [s for s in subdirs if (repo_root / s).exists()]
    if not targets or not RUFF_SELECT:
        return [], []
    known, unknown = resolve_rules(repo_root)
    if not known:
        return [], unknown
    _, out, err = _run(
        [
            "check", *targets,
            "--isolated",
            "--select", ",".join(known),
            "--target-version", TARGET_VERSION,
            "--line-length", LINE_LENGTH,
            "--output-format", "json",
            "--no-cache",
        ],
        repo_root,
    )
    if not out.strip() and err.strip():
        raise RuntimeError(f"ruff idiom detection failed: {err.strip()[:400]}")
    instances: list[dict] = []
    for f in _parse_json(out, repo_root):
        mapped = RUFF_RULE_TO_IDIOM.get(f.code)
        if not mapped:
            continue
        idiom_id, verdict = mapped
        instances.append(
            {
                "file": f.file,
                "line_start": f.line_start,
                "line_end": f.line_end,
                "idiom_id": idiom_id,
                "verdict": verdict,
                "confidence": "high",
                "detector": "ruff",
                "rule": f.code,
                "snippet": f.message[:300],
            }
        )
    return instances, unknown


def project_violations(repo_root: Path) -> tuple[list[RuffFinding], int]:
    """Ruff run under the project's OWN pyproject config. Returns (findings, exit_code)."""
    code, out, _ = _run(["check", ".", "--output-format", "json", "--no-cache"], repo_root)
    return _parse_json(out, repo_root), code


def suppressed_violations(repo_root: Path, subdirs: list[str]) -> list[RuffFinding]:
    """Same rule selection as the project, but with its `ignore` list cleared."""
    targets = [s for s in subdirs if (repo_root / s).exists()]
    _, out, _ = _run(
        [
            "check", *targets,
            "--config", 'lint.select=["E","W","F","I","C","B","UP","N","RUF","Q"]',
            "--config", "lint.ignore=[]",
            "--config", f"line-length={LINE_LENGTH}",
            "--output-format", "json",
            "--no-cache",
        ],
        repo_root,
    )
    return _parse_json(out, repo_root)


def format_drift(repo_root: Path, subdirs: list[str]) -> tuple[set[str], int, int]:
    """Files that `ruff format` would rewrite. Returns (files, would_reformat, ok)."""
    targets = [s for s in subdirs if (repo_root / s).exists()]
    _, out, err = _run(["format", "--check", *targets], repo_root)
    text = out + err
    drifted: set[str] = set()
    for line in text.splitlines():
        if line.startswith("Would reformat:"):
            drifted.add(line.split(":", 1)[1].strip().replace("\\", "/"))
    ok = 0
    for line in text.splitlines():
        if "already formatted" in line:
            for tok in line.split():
                if tok.isdigit():
                    ok = int(tok)
                    break
    return drifted, len(drifted), ok


def gate_exit_codes(repo_root: Path) -> dict[str, int]:
    """The three gates compared in the enforcement sheet."""
    ci, _, _ = _run(["check", "--fix-only", "--diff", "--exit-non-zero-on-fix"], repo_root)
    plain, _, _ = _run(["check", "."], repo_root)
    fmt, _, _ = _run(["format", "--check", "."], repo_root)
    return {"ci_gate": ci, "plain_check": plain, "format_check": fmt}
