"""Which files carry each idiom's FIRST use in each repository?

    uv run --no-project --python 3.14 python src/peptime/adoption/firstuse_files.py

Explanatory, not pre-registered. H9 found first uses that precede the
repository's requires-python floor. Explaining only those anomalies would be
biased, so this locates the files for EVERY first use, early or not; the
analysis then compares where early and on-time first uses live.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[2]))
from peptime.adoption.detectors import count_source  # noqa: E402
from peptime.adoption.scan import EXCLUDE_DIRS, REPOS, Blobs, tree_entries  # noqa: E402

DERIVED = HERE.parents[3] / "data" / "derived"


def main() -> int:
    adoption = json.loads((DERIVED / "adoption.json").read_text(encoding="utf-8"))
    meta = {m["key"]: m for m in adoption["idioms"]}
    snaps = {}
    for line in open(DERIVED / "adoption_snapshots.jsonl", encoding="utf-8"):
        r = json.loads(line)
        d = r["commit_date"][:10] if r["snapshot"] == "HEAD" else r["snapshot"]
        snaps[(r["repo"], d)] = r["sha"]
    out, cache = [], {}
    by_repo: dict[str, list[dict]] = {}
    for fu in adoption["first_use"]:
        if fu["first_use"]:
            by_repo.setdefault(fu["repo"], []).append(fu)
    for repo, items in sorted(by_repo.items()):
        gdir = REPOS / (repo.replace("/", "__", 1) + ".git")
        blobs = Blobs(gdir)
        for fu in items:
            key = fu["idiom"]
            col = f"{key}_modern" if meta[key]["paired"] else key
            sha = snaps[(repo, fu["first_use"])]
            paths = []
            for blob, path in tree_entries(gdir, sha):
                if not path.endswith(".py") or EXCLUDE_DIRS.intersection(path.split("/")):
                    continue
                if blob not in cache:
                    cache[blob] = count_source(blobs.read(blob))
                r = cache[blob]
                if r["parsed"] and r["counts"][col] > 0:
                    paths.append(path)
            out.append({"repo": repo, "idiom": key, "first_use": fu["first_use"], "paths": paths})
        blobs.close()
        print(f"  {repo:30s} {len(items)} first uses located", flush=True)
    (DERIVED / "firstuse_files.json").write_text(json.dumps(out), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
