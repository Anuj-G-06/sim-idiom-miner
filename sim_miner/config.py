"""Runtime configuration, from `.env`.

One mechanism for everything a run needs to be told: the GitHub token and
where data lives. No second config format, and no interactive login step.

    GITHUB_TOKEN=ghp_...        required for the frame and gate stages
    SIM_DATA=/path/to/data      optional, moves the whole data tree
    SIM_CACHE=/path/to/repos    optional, moves just the clones

Resolution order, and why:

    1. the real environment    CI injects secrets this way, and an explicit
                               export must beat a stale file on disk
    2. .env                    local development, gitignored, per-checkout
    3. `gh auth token`         convenience only, so an already-signed-in
                               laptop needs no setup at all

Unauthenticated is deliberately NOT a fallback. Search allows ~10
requests/minute and core 60/hour, against 5,000 authenticated. An
anonymous run does not fail cleanly: it crawls, then starts returning 403s
partway through, which reads as a bug in the pipeline rather than a
missing credential.

`params.yaml` is something else -- the parameter catalogue the criterion
is written against, read only by the docs generator. It is not runtime
configuration and nothing here touches it.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

TOKEN_VARS = ("GITHUB_TOKEN", "GH_TOKEN")


def parse_env(text: str) -> dict[str, str]:
    """Parse .env contents. Tolerant, because people paste from a shell."""
    out: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        key, sep, value = line.partition("=")
        if not sep:
            continue                      # not an assignment; skip, do not fail
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        # An empty value means "not set". `GITHUB_TOKEN=` in a half-filled
        # file must not read as a credential, or the run fails later with a
        # 401 instead of a clear message now.
        if key and value:
            out[key] = value
    return out


def read_env(root: Path | str | None = None) -> dict[str, str]:
    path = Path(root or Path(__file__).resolve().parent.parent) / ".env"
    if not path.exists():
        return {}
    return parse_env(path.read_text(encoding="utf-8"))


def load_env(root: Path | str | None = None) -> dict[str, str]:
    """Copy .env into os.environ WITHOUT overwriting anything already set."""
    values = read_env(root)
    for k, v in values.items():
        os.environ.setdefault(k, v)
    return values


def _gh_token() -> str | None:
    try:
        p = subprocess.run(["gh", "auth", "token"], capture_output=True,
                           text=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return None
    tok = (p.stdout or "").strip()
    return tok if p.returncode == 0 and tok else None


def github_token(root: Path | str | None = None, *, allow_gh: bool = True) -> str | None:
    """The token to authenticate with, or None."""
    for var in TOKEN_VARS:
        if os.environ.get(var):
            return os.environ[var]
    values = read_env(root)
    for var in TOKEN_VARS:
        if values.get(var):
            return values[var]
    return _gh_token() if allow_gh else None


def require_github_token(root: Path | str | None = None) -> str:
    tok = github_token(root)
    if tok:
        return tok
    raise SystemExit(
        "No GitHub token.\n"
        "  Put GITHUB_TOKEN in .env (copy .env.example), export it, or run\n"
        "  `gh auth login`. Unauthenticated access is 60 requests/hour and\n"
        "  will fail partway through rather than up front.")
