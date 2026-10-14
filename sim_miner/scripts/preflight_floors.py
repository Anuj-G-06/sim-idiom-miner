"""Pre-flight: can the corpus actually answer the question we are asking of it?

Reads each repo's declared interpreter floor at HEAD and reports, per idiom,
how many repos could use it unconditionally. If an idiom has a handful of
eligible repos, it cannot support a claim and we need to know that BEFORE
mining, not after.

HEAD only -- the per-commit step function needs clones. So this is an upper
bound on eligibility: a repo whose floor reaches 3.12 today may have reached it
last month, long after the idiom shipped.

    python scripts/preflight_floors.py
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sim_miner.corpus.floor import effective_floor  # noqa: E402
from sim_miner.corpus.pep_registry import load_allowlist, load_registry  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "corpus.jsonl"
OUT = ROOT.parent / "data" / "external" / "preflight-floors.json"

MANIFESTS = ("pyproject.toml", "setup.py", "setup.cfg")
_REQ = re.compile(r"""requires[-_]python\s*=\s*["']([^"']+)["']""", re.I)
_CLS = re.compile(r"Programming Language :: Python :: (\d+\.\d+)")


def fetch(full_name: str, branch: str, path: str) -> str | None:
    url = "https://raw.githubusercontent.com/%s/%s/%s" % (full_name, branch, path)
    p = subprocess.run(
        ["curl", "-sS", "-L", "--max-time", "25", url],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    out = p.stdout or ""
    return None if (p.returncode or out.startswith("404")) else out


def floor_for(full_name: str, branch: str):
    for m in MANIFESTS:
        text = fetch(full_name, branch, m)
        if not text:
            continue
        req = _REQ.search(text)
        cls = _CLS.findall(text)
        f = effective_floor(req.group(1) if req else None, cls)
        if f:
            return f, m, bool(req)
    return None, None, False


def main() -> int:
    rows = [
        json.loads(l)
        for l in CORPUS.read_text(encoding="utf-8").splitlines()
        if l.strip()
    ]
    allow, reg = load_allowlist(), load_registry()

    floors = {}
    for i, r in enumerate(rows, 1):
        f, src, declared = floor_for(r["full_name"], r.get("default_branch") or "HEAD")
        floors[r["full_name"]] = {
            "floor": list(f) if f else None,
            "source": src,
            "declared": declared,
        }
        print(
            "  %2d/%d  %-36s %-7s %s"
            % (
                i,
                len(rows),
                r["full_name"][:36],
                ".".join(map(str, f)) if f else "unknown",
                src or "-",
            ),
            flush=True,
        )

    known = [tuple(v["floor"]) for v in floors.values() if v["floor"]]
    per_idiom = {}
    for pep, entry in sorted(allow.items()):
        p = reg.get(pep)
        if not p or not p.python_version:
            continue
        need = p.python_version
        eligible = sum(1 for f in known if f >= need)
        per_idiom[pep] = {
            "name": entry.name,
            "needs": ".".join(map(str, need)),
            "wave": entry.wave,
            "eligible_repos": eligible,
            "of_known": len(known),
        }

    OUT.write_text(
        json.dumps(
            {
                "corpus": len(rows),
                "floor_known": len(known),
                "floors": floors,
                "per_idiom": per_idiom,
            },
            indent=1,
        )
        + "\n",
        encoding="utf-8",
    )

    print("\n  floor known for %d of %d repos\n" % (len(known), len(rows)))
    print(
        "  %-5s %-42s %-6s %-5s %s"
        % ("PEP", "idiom", "needs", "wave", "eligible repos")
    )
    for pep, d in sorted(
        per_idiom.items(), key=lambda kv: (-kv[1]["eligible_repos"], kv[0])
    ):
        bar = "#" * int(d["eligible_repos"] / max(len(known), 1) * 30)
        print(
            "  %-5s %-42s %-6s %-5s %3d  %s"
            % (
                pep,
                d["name"][:42],
                d["needs"],
                d["wave"] or "-",
                d["eligible_repos"],
                bar,
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
