"""Pick the idiom-adoption corpus by popularity and hard gates - never by outcome.

    uv run python -m peptime.adoption.corpus [--top 150] [--want 20]

Candidates are the most-downloaded PyPI projects (top-pypi-packages snapshot in
data/raw/). Each is mapped to its GitHub repository through PyPI's own JSON API,
then passed through gates that are fixed here, before any idiom has been
counted, so the corpus cannot be tuned toward a result:

    G1  a github.com source repository is declared on PyPI
    G2  GitHub reports Python as the primary language
    G3  not archived, not a fork
    G4  history starts before Python 3.5.0 final (2015-09-13, official release
        data) - so every 3.5+ idiom in the panel is observed from BEFORE it
        existed, not only mid-adoption
    G5  repository size <= 500 MB (a compute cap, unrelated to idioms)

The first WANT candidates that pass, in download-rank order, form the corpus.
Every candidate's gate trail is written out, including the rejected ones.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RAW = ROOT / "data" / "raw"
DERIVED = ROOT / "data" / "derived"

HISTORY_BEFORE = "2015-09-13"   # Python 3.5.0 final, peps.python.org/api/python-releases.json
MAX_SIZE_KB = 500_000

GITHUB = re.compile(r"https?://(?:www\.)?github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)")
# PyPI project_urls keys that name the source repository, most specific first.
SOURCE_KEYS = ("source", "source code", "repository", "code", "github", "homepage", "home")


def pypi_json(project: str) -> dict | None:
    url = f"https://pypi.org/pypi/{project}/json"
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError:
        return None


def github_repo(info: dict) -> str | None:
    urls = {k.lower(): v for k, v in (info.get("project_urls") or {}).items() if v}
    ordered = [urls[k] for k in SOURCE_KEYS if k in urls] + list(urls.values())
    if info.get("home_page"):
        ordered.append(info["home_page"])
    for u in ordered:
        m = GITHUB.match(u.strip())
        if m:
            owner, name = m.group(1), m.group(2)
            name = name.removesuffix(".git")
            if owner.lower() in {"sponsors", "orgs"}:
                continue
            return f"{owner}/{name}"
    return None


def gh(*args: str) -> str:
    return subprocess.run(["gh", "api", *args], capture_output=True, encoding="utf-8",
                          errors="replace", check=True).stdout


def earliest_commit(full_name: str) -> str | None:
    """Oldest commit on the default branch: the last page of a per_page=1 listing."""
    head = gh("-i", f"repos/{full_name}/commits?per_page=1")
    m = re.search(r'<[^>]*[?&]page=(\d+)>; rel="last"', head)
    page = m.group(1) if m else "1"
    body = json.loads(gh(f"repos/{full_name}/commits?per_page=1&page={page}"))
    if not body:
        return None
    c = body[0]["commit"]
    return min(c["author"]["date"], c["committer"]["date"])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=150)
    ap.add_argument("--want", type=int, default=20)
    args = ap.parse_args()

    top = json.loads((RAW / "top-pypi-packages.json").read_text(encoding="utf-8"))
    trail, chosen, seen = [], [], set()
    for rank, row in enumerate(top["rows"][: args.top], start=1):
        if len(chosen) >= args.want:
            break
        rec = {"rank": rank, "project": row["project"], "downloads_30d": row["download_count"]}
        trail.append(rec)
        meta = pypi_json(row["project"])
        repo = github_repo(meta["info"]) if meta else None
        if not repo:
            rec["excluded"] = "G1: no github.com source repository declared on PyPI"
            continue
        try:
            gm = json.loads(gh(f"repos/{repo}"))
        except subprocess.CalledProcessError:
            rec["excluded"] = f"G1: declared repository {repo} not reachable"
            continue
        full = gm["full_name"]  # follows renames
        rec.update(repo=full, language=gm.get("language"), size_kb=gm.get("size"),
                   archived=gm.get("archived"), fork=gm.get("fork"),
                   default_branch=gm.get("default_branch"), stars=gm.get("stargazers_count"))
        if full.lower() in seen:
            rec["excluded"] = "duplicate: repository already selected for a higher-ranked project"
            continue
        if gm.get("language") != "Python":
            rec["excluded"] = f"G2: primary language is {gm.get('language')}"
            continue
        if gm.get("archived") or gm.get("fork"):
            rec["excluded"] = "G3: archived or fork"
            continue
        first = earliest_commit(full)
        rec["first_commit"] = first
        if not first or first[:10] >= HISTORY_BEFORE:
            rec["excluded"] = f"G4: history starts {first[:10] if first else 'unknown'}, not before {HISTORY_BEFORE}"
            continue
        if (gm.get("size") or 0) > MAX_SIZE_KB:
            rec["excluded"] = f"G5: {gm.get('size'):,} KB exceeds {MAX_SIZE_KB:,} KB"
            continue
        rec["selected"] = True
        seen.add(full.lower())
        chosen.append(rec)
        print(f"  #{rank:<4d} {row['project']:24s} -> {full:36s} since {first[:10]}  {gm.get('size'):>9,} KB")
        time.sleep(0.2)

    DERIVED.mkdir(parents=True, exist_ok=True)
    out = {
        "source": "data/raw/top-pypi-packages.json",
        "top_pypi_last_update": top.get("last_update"),
        "gates": {"history_before": HISTORY_BEFORE, "max_size_kb": MAX_SIZE_KB,
                  "language": "Python", "exclude": ["archived", "fork"]},
        "want": args.want,
        "selected": [r["repo"] for r in chosen],
        "trail": trail,
    }
    (DERIVED / "corpus.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"selected {len(chosen)} of {len(trail)} examined candidates")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
