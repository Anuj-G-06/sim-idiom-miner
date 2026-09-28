"""Stage 2 - discover what the acquired repo actually is.

Nothing about the project may be hardcoded: the tool takes an arbitrary GitHub
repo, so the source trees, the importable package name, and above all the
Python floor have to be READ FROM THE REPO.

The floor matters more than it looks. `requires-python = ">=3.10"` is what makes
the absence of PEP 695 type parameters correct rather than a defect, and it is
what the PEP coverage classifier uses to separate "not adopted" from "not
available". Guessing it would silently invalidate the whole age-fairness axis,
so when it cannot be read we say so rather than assuming a default.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    tomllib = None

SKIP_DIRS = {
    ".git", ".github", "__pycache__", ".venv", "venv", "env", "build", "dist",
    ".tox", ".mypy_cache", ".ruff_cache", ".pytest_cache", "node_modules",
    "site-packages", ".eggs",
}
TEST_DIR_NAMES = {"tests", "test", "testing"}


@dataclass
class ProjectInfo:
    name: str | None
    package: str | None            # importable top-level package
    source_trees: list[str]        # dirs to analyse
    test_trees: list[str]
    requires_python: str | None
    python_floor: tuple[int, ...] | None
    floor_source: str              # how the floor was determined - or why it wasn't
    has_ruff_config: bool
    ruff_target_version: str | None
    py_file_count: int
    notes: list[str] = field(default_factory=list)

    @property
    def all_trees(self) -> list[str]:
        return [*self.source_trees, *self.test_trees]

    @property
    def floor_str(self) -> str:
        return ".".join(map(str, self.python_floor)) if self.python_floor else "unknown"


def _parse_floor(requires: str | None) -> tuple[tuple[int, ...] | None, str]:
    """Lowest interpreter allowed by a requires-python specifier."""
    if not requires:
        return None, "no requires-python declared"
    # >=3.10  |  >= 3.10, <3.15  |  ~=3.10
    best = None
    for m in re.finditer(r"(>=|~=|==|>)\s*(\d+)\.(\d+)", requires):
        op, major, minor = m.group(1), int(m.group(2)), int(m.group(3))
        v = (major, minor + 1) if op == ">" else (major, minor)
        if best is None or v < best:
            best = v
    if best:
        return best, f"parsed from requires-python = {requires!r}"
    return None, f"requires-python = {requires!r} present but no lower bound parsed"


def _load_pyproject(root: Path) -> dict:
    p = root / "pyproject.toml"
    if not p.exists() or tomllib is None:
        return {}
    try:
        return tomllib.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _count_py(root: Path, trees: list[str]) -> int:
    n = 0
    for t in trees:
        base = root / t
        if base.exists():
            n += sum(1 for p in base.rglob("*.py") if not (set(p.parts) & SKIP_DIRS))
    return n


def _candidate_packages(root: Path) -> list[str]:
    """Top-level dirs that look like importable packages."""
    out = []
    for child in sorted(root.iterdir()):
        if not child.is_dir() or child.name in SKIP_DIRS or child.name.startswith("."):
            continue
        if child.name in TEST_DIR_NAMES:
            continue
        if (child / "__init__.py").exists():
            out.append(child.name)
        elif child.name in {"src"}:
            for sub in sorted(child.iterdir()):
                if sub.is_dir() and (sub / "__init__.py").exists():
                    out.append(f"src/{sub.name}")
    return out


def discover(root: Path) -> ProjectInfo:
    notes: list[str] = []
    data = _load_pyproject(root)
    project = data.get("project", {}) if isinstance(data, dict) else {}
    tool = data.get("tool", {}) if isinstance(data, dict) else {}

    name = project.get("name")
    requires = project.get("requires-python")
    floor, floor_src = _parse_floor(requires)

    ruff_cfg = tool.get("ruff", {}) if isinstance(tool, dict) else {}
    has_ruff = bool(ruff_cfg) or (root / "ruff.toml").exists() or (root / ".ruff.toml").exists()
    ruff_target = ruff_cfg.get("target-version") if isinstance(ruff_cfg, dict) else None

    packages = _candidate_packages(root)
    package = None
    if name:
        norm = name.replace("-", "_")
        for cand in packages:
            if cand.split("/")[-1] in {norm, name}:
                package = cand.split("/")[-1]
                break
    if package is None and packages:
        package = packages[0].split("/")[-1]
        notes.append(f"package inferred from directory layout: {package!r}")

    source_trees = packages or ([package] if package else [])
    test_trees = [d.name for d in sorted(root.iterdir())
                  if d.is_dir() and d.name in TEST_DIR_NAMES and any(d.rglob("*.py"))]

    if not source_trees:
        notes.append("no importable package directory found at the repo root")
    if not test_trees:
        notes.append("no top-level test directory found")
    if floor is None:
        notes.append("PYTHON FLOOR UNKNOWN - version-gating of PEPs cannot be applied; "
                     "out-of-range classification will be skipped and flagged")

    return ProjectInfo(
        name=name, package=package,
        source_trees=source_trees, test_trees=test_trees,
        requires_python=requires, python_floor=floor, floor_source=floor_src,
        has_ruff_config=has_ruff, ruff_target_version=ruff_target,
        py_file_count=_count_py(root, [*source_trees, *test_trees]),
        notes=notes,
    )
