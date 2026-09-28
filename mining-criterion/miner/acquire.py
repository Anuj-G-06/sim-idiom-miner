"""Stage 1 - acquire the repository under analysis.

The tool's input is a GitHub repo, so this stage owns everything that turns a
repo reference into a pinned, reproducible working tree:

  owner/name or a full URL  ->  clone  ->  resolve ref  ->  PINNED SHA

Everything downstream (blame dates, line numbers, file contents) is keyed to
that SHA. Re-running with the same SHA reproduces the analysis exactly; without
pinning, a moving branch would silently change the numbers between runs.

Clones are cached by repo slug and reused. `--ref` accepts a tag, branch, or
SHA; when omitted the default branch is used and its current SHA recorded.
"""

from __future__ import annotations

import hashlib
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

GITHUB_SLUG = re.compile(r"^(?:https?://github\.com/|git@github\.com:)?([\w.-]+)/([\w.-]+?)(?:\.git)?/?$")


@dataclass
class RepoContext:
    slug: str                  # owner/name
    url: str
    ref_requested: str | None
    commit: str                # pinned SHA - the reproducibility anchor
    commit_date: str
    ref_resolved: str          # what the ref actually resolved to
    path: Path                 # local clone path
    default_branch: str
    first_commit_date: str | None = None
    total_commits: int = 0
    notes: list[str] = field(default_factory=list)

    @property
    def short(self) -> str:
        return self.commit[:12]

    @property
    def out_key(self) -> str:
        """Stable per-(repo, commit) output directory name."""
        return f"{self.slug.replace('/', '__')}@{self.commit[:7]}"


def parse_repo(value: str) -> tuple[str, str]:
    """Accept owner/name, https://github.com/owner/name(.git), or git@ form."""
    v = value.strip()
    if Path(v).expanduser().exists():           # already a local clone
        return "", str(Path(v).expanduser().resolve())
    m = GITHUB_SLUG.match(v)
    if not m:
        raise ValueError(f"cannot parse repo reference: {value!r}")
    slug = f"{m.group(1)}/{m.group(2)}"
    return slug, f"https://github.com/{slug}.git"


def _git(cwd: Path | None, *args: str, timeout: int = 900, check: bool = False) -> str:
    proc = subprocess.run(
        ["git", *args], cwd=str(cwd) if cwd else None, capture_output=True,
        text=True, encoding="utf-8", errors="replace", timeout=timeout,
    )
    if check and proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {(proc.stderr or '').strip()[:300]}")
    return proc.stdout or ""


def acquire(repo: str, workdir: Path, ref: str | None = None, refresh: bool = False) -> RepoContext:
    """Clone (or reuse) `repo` under `workdir` and pin it to a concrete SHA."""
    slug, url = parse_repo(repo)
    workdir.mkdir(parents=True, exist_ok=True)
    notes: list[str] = []

    if not slug:  # caller passed an existing local clone
        path = Path(url)
        inside = _git(path, "rev-parse", "--is-inside-work-tree").strip()
        if inside != "true":
            raise ValueError(f"{path} exists but is not a git work tree")
        origin = _git(path, "remote", "get-url", "origin").strip()
        m = GITHUB_SLUG.match(origin) if origin else None
        slug = f"{m.group(1)}/{m.group(2)}" if m else path.name
        url = origin or str(path)
        notes.append(f"used existing local clone at {path}")
    else:
        digest = hashlib.sha1(slug.encode()).hexdigest()[:8]
        path = workdir / f"{slug.replace('/', '__')}-{digest}"
        if path.exists() and not refresh:
            _git(path, "fetch", "--quiet", "--all", "--tags")
            notes.append("reused cached clone (fetched latest refs)")
        else:
            if path.exists():
                _git(None, "-C", str(path.parent), "clean", "-qfdx", path.name)
            _git(None, "clone", "--quiet", url, str(path), check=True)
            notes.append("fresh clone")

    default_branch = ""
    head_ref = _git(path, "symbolic-ref", "--quiet", "refs/remotes/origin/HEAD").strip()
    if head_ref:
        default_branch = head_ref.rsplit("/", 1)[-1]
    if not default_branch:
        default_branch = "main"

    target = ref or f"origin/{default_branch}"
    sha = _git(path, "rev-parse", target).strip()
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        # try as a tag
        sha = _git(path, "rev-parse", f"tags/{target}").strip()
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError(f"could not resolve ref {target!r} in {slug}")

    _git(path, "checkout", "--quiet", "--force", sha, check=True)
    commit_date = _git(path, "log", "-1", "--format=%cI", sha).strip()
    first = _git(path, "log", "--reverse", "--format=%cI").splitlines()
    total = _git(path, "rev-list", "--count", sha).strip()

    return RepoContext(
        slug=slug, url=url, ref_requested=ref, commit=sha, commit_date=commit_date,
        ref_resolved=target, path=path, default_branch=default_branch,
        first_commit_date=first[0] if first else None,
        total_commits=int(total) if total.isdigit() else 0,
        notes=notes,
    )
