"""Snapshot every external source this analysis reads, with provenance.

    uv run python -m peptime.sources

This is the only networked step of the metadata pipeline. Every file lands in
data/raw/ and gets a manifest entry (URL, final URL after redirects, UTC fetch
time, byte count, SHA-256), so each number in the artifact traces back to a
specific, re-checkable copy of a source rather than to "the website".

Sources, and why each is trusted:

    peps.json            the official PEP index API, generated from the PEP
                         sources by the PEP editors' build
    python-releases.json official release data published on peps.python.org
                         (feature freeze, first release, every release stage,
                         each marked "actual" or "expected")
    release-cycle.json   same site; per-branch status and end-of-life
    python.org releases  python.org's own downloads API - an independent
                         cross-check for release dates
    endoflife.date       community-maintained, used ONLY as a cross-check
    top-pypi-packages    monthly dump of PyPI download counts (BigQuery), used
                         to pick the adoption corpus by popularity, never by
                         idiom counts
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
CACHE = ROOT / "cache"
PEPS_REPO = CACHE / "peps"

SOURCES = {
    "peps.json": "https://peps.python.org/api/peps.json",
    "python-releases.json": "https://peps.python.org/api/python-releases.json",
    "release-cycle.json": "https://peps.python.org/api/release-cycle.json",
    "pyorg-releases.json": "https://www.python.org/api/v2/downloads/release/?is_published=true",
    "endoflife-python.json": "https://endoflife.date/api/python.json",
    "top-pypi-packages.json": "https://hugovk.dev/top-pypi-packages/top-pypi-packages.min.json",
}


def fetch(name: str, url: str, timeout: int = 120) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "peptime-research/0.1"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = r.read()
        final_url, status = r.geturl(), r.status
    json.loads(body)  # every source is JSON; fail loudly rather than store an error page
    (RAW / name).write_bytes(body)
    return {
        "file": name,
        "url": url,
        "final_url": final_url,
        "http_status": status,
        "fetched_at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "bytes": len(body),
        "sha256": hashlib.sha256(body).hexdigest(),
    }


def pin_peps_repo() -> dict:
    """Record the exact python/peps commit the status history is mined from."""
    def git(*args: str) -> str:
        # Commit metadata contains non-ASCII author names; the Windows default
        # codec (cp1252) cannot decode all of them.
        return subprocess.run(["git", "-C", str(PEPS_REPO), *args], capture_output=True,
                              encoding="utf-8", errors="replace", check=True).stdout.strip()
    sha, date = git("log", "-1", "--format=%H|%cI").split("|")
    root = git("rev-list", "--max-parents=0", "HEAD").splitlines()[0]
    return {
        "repo": "https://github.com/python/peps",
        "local_clone": str(PEPS_REPO),
        "head_sha": sha,
        "head_commit_date": date,
        "commit_count": int(git("rev-list", "--count", "HEAD")),
        "first_commit": git("log", "-1", "--format=%H|%aI|%an|%s", root),
    }


def main() -> int:
    RAW.mkdir(parents=True, exist_ok=True)
    manifest = {"sources": [], "peps_repo": None}
    for name, url in SOURCES.items():
        entry = fetch(name, url)
        manifest["sources"].append(entry)
        print(f"  {name:26s} {entry['bytes']:>9,d} B  sha256 {entry['sha256'][:12]}  {entry['final_url']}")
    manifest["peps_repo"] = pin_peps_repo()
    print(f"  python/peps @ {manifest['peps_repo']['head_sha'][:10]} "
          f"({manifest['peps_repo']['commit_count']:,} commits)")
    (RAW / "MANIFEST.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
