"""Stage 1–2 data access, over the `gh` CLI so it uses the operator's own token.

Unauthenticated search is ~10 requests/minute and core is 60/hour, which cannot
gate a real candidate pool. `gh api` carries the signed-in token (5,000/hour),
and keeps credentials out of this file entirely.

Everything here is I/O. The decisions live in gates.py and score.py, which take
plain dataclasses and are tested without a network.
"""
from __future__ import annotations

import json
import subprocess
import time

from .gates import Candidate

PACKAGING_MANIFESTS = ("pyproject.toml", "setup.py", "setup.cfg")


class GhError(RuntimeError):
    pass


def gh_api(path: str, *, paginate: bool = False, jq: str | None = None) -> object:
    cmd = ["gh", "api", path]
    if paginate:
        cmd.append("--paginate")
    if jq:
        cmd += ["--jq", jq]
    p = subprocess.run(cmd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if p.returncode != 0:
        raise GhError((p.stderr or "").strip()[:200])
    out = (p.stdout or "").strip()
    if not out:
        return None
    if jq:
        return [json.loads(l) for l in out.splitlines() if l.strip()]
    return json.loads(out)


def search_repos(query: str, want: int, *, pause: float = 1.0) -> list[dict]:
    """Search, paging to `want`. GitHub caps any one query at 1,000 results."""
    got: list[dict] = []
    for page in range(1, 11):                      # 10 x 100 = the hard cap
        if len(got) >= want:
            break
        path = ("search/repositories?q=%s&per_page=100&page=%d&sort=stars&order=desc"
                % (query.replace(" ", "+"), page))
        data = gh_api(path)
        items = (data or {}).get("items") or []
        if not items:
            break
        got.extend(items)
        time.sleep(pause)
    return got[:want]


def _count_py_files(full_name: str, sha: str) -> tuple[int, int, bool]:
    """(py_files, notebooks, has_packaging_manifest) from one recursive tree call."""
    tree = gh_api("repos/%s/git/trees/%s?recursive=1" % (full_name, sha))
    entries = (tree or {}).get("tree") or []
    paths = [e["path"] for e in entries if e.get("type") == "blob"]
    py = sum(1 for p in paths if p.endswith(".py"))
    nb = sum(1 for p in paths if p.endswith(".ipynb"))
    manifest = any(p in PACKAGING_MANIFESTS for p in paths)
    return py, nb, manifest


def _count_committers(full_name: str) -> int:
    """Contributor count. The API pages at 100; we only need to compare to a floor."""
    try:
        data = gh_api("repos/%s/contributors?per_page=100&anon=false" % full_name)
    except GhError:
        return 0
    return len(data or [])


def to_candidate(item: dict) -> Candidate | None:
    """Build a Candidate from a search hit plus the two extra calls it needs."""
    full_name = item["full_name"]
    sha = (item.get("default_branch") or "HEAD")
    try:
        py, nb, manifest = _count_py_files(full_name, sha)
    except GhError:
        return None
    total_files = max(py + nb, 1)
    lic = (item.get("license") or {}).get("spdx_id")
    if lic in ("NOASSERTION", "NONE"):
        lic = None
    return Candidate(
        full_name=full_name,
        stars=item.get("stargazers_count", 0),
        is_fork=bool(item.get("fork")),
        is_archived=bool(item.get("archived")),
        is_mirror=bool(item.get("mirror_url")),
        is_template=bool(item.get("is_template")),
        py_files=py,
        committers=_count_committers(full_name),
        license_spdx=lic,
        has_packaging_manifest=manifest,
        notebook_share=nb / total_files,
    )
