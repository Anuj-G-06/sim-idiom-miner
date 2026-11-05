"""Quarterly snapshot scan: idiom counts for every (repository, quarter).

    uv run --no-project --python 3.14 python src/peptime/adoption/scan.py

Standard library only, so it can run under the NEWEST grammar available: code
written in 2025-26 may use 3.14-only syntax, and parsing it with an older
interpreter would silently drop exactly the most recent files.

Why snapshots and not `git blame`: blame sees only lines that SURVIVE at one
commit, so legacy code that was later rewritten is invisible and adoption
looks earlier and higher than it was. A snapshot is what the code actually
was on that date.

Method, per repository (bare clone, no checkout):
  * snapshot = last first-parent commit on the default branch before 00:00 UTC
    on the first day of each quarter, 2013Q1 .. 2026Q3, plus HEAD
  * `git ls-tree` lists .py blobs; vendored trees are excluded (EXCLUDE_DIRS)
  * blobs stream through one `git cat-file --batch` process; each distinct
    blob is parsed once and reused by every snapshot that contains it
  * the raw requires-python specifier is read from pyproject.toml / setup.cfg /
    setup.py at the repository root (evaluated to a floor later)
"""

from __future__ import annotations

import ast
import configparser
import json
import subprocess
import sys
import tomllib
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[2]))  # src/, for the detectors
from peptime.adoption.detectors import COUNTERS, count_source  # noqa: E402

ROOT = HERE.parents[3]
REPOS = ROOT / "cache" / "repos"
OUT = ROOT / "data" / "derived" / "adoption_snapshots.jsonl"

EXCLUDE_DIRS = {"_vendor", "vendor", "vendored", "third_party", "thirdparty", "extern",
                "externals", "_distutils"}
FIRST, LAST = (2013, 1), (2026, 7)


def quarters() -> list[str]:
    out, (y, m) = [], FIRST
    while (y, m) <= LAST:
        out.append(date(y, m, 1).isoformat())
        m += 3
        if m > 12:
            y, m = y + 1, m - 12
    return out


def git(gdir: Path, *args: str) -> str:
    return subprocess.run(["git", "--git-dir", str(gdir), *args], capture_output=True,
                          encoding="utf-8", errors="replace").stdout


class Blobs:
    """One long-lived `git cat-file --batch` process per repository."""

    def __init__(self, gdir: Path):
        self.p = subprocess.Popen(["git", "--git-dir", str(gdir), "cat-file", "--batch"],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE)

    def read(self, sha: str) -> bytes:
        self.p.stdin.write(f"{sha}\n".encode())
        self.p.stdin.flush()
        header = self.p.stdout.readline().split()
        if len(header) < 3 or header[1] != b"blob":
            return b""
        body = self.p.stdout.read(int(header[2]))
        self.p.stdout.read(1)  # trailing newline
        return body

    def close(self) -> None:
        self.p.stdin.close()
        self.p.wait()


def tree_entries(gdir: Path, sha: str, recursive: bool = True) -> list[tuple[str, str]]:
    args = ["ls-tree", "-z", *(["-r"] if recursive else []), sha]
    out = []
    for rec in git(gdir, *args).split("\0"):
        if not rec:
            continue
        meta, path = rec.split("\t", 1)
        _, kind, blob = meta.split()
        if kind == "blob":
            out.append((blob, path))
    return out


def requires_python(files: dict[str, bytes]) -> dict | None:
    if (raw := files.get("pyproject.toml")) is not None:
        try:
            spec = tomllib.loads(raw.decode("utf-8", "replace")).get("project", {}).get("requires-python")
            if spec:
                return {"source": "pyproject.toml", "spec": spec}
        except tomllib.TOMLDecodeError:
            pass
    if (raw := files.get("setup.cfg")) is not None:
        cp = configparser.ConfigParser(interpolation=None, strict=False)
        try:
            cp.read_string(raw.decode("utf-8", "replace"))
            spec = cp.get("options", "python_requires", fallback=None)
            if spec:
                return {"source": "setup.cfg", "spec": spec.strip()}
        except configparser.Error:
            pass
    if (raw := files.get("setup.py")) is not None:
        try:
            for node in ast.walk(ast.parse(raw)):
                if isinstance(node, ast.Call):
                    for kw in node.keywords:
                        if kw.arg == "python_requires" and isinstance(kw.value, ast.Constant) \
                                and isinstance(kw.value.value, str):
                            return {"source": "setup.py", "spec": kw.value.value}
        except (SyntaxError, ValueError):
            pass
    return None


def scan_repo(gdir_str: str) -> list[dict]:
    gdir = Path(gdir_str)
    repo = gdir.name.removesuffix(".git").replace("__", "/", 1)
    blobs = Blobs(gdir)
    cache: dict[str, dict] = {}
    rows, prev_sha = [], None
    head_sha, head_date = git(gdir, "log", "-1", "--format=%H|%cI", "HEAD").strip().split("|")
    points = [(q, git(gdir, "rev-list", "-1", "--first-parent", f"--before={q}T00:00:00Z", "HEAD").strip())
              for q in quarters()] + [("HEAD", head_sha)]
    for label, sha in points:
        if not sha:
            continue  # repository had no commits yet
        if sha == prev_sha and rows:
            rows.append({**rows[-1], "snapshot": label, "carried_forward": True})
            continue
        prev_sha = sha
        commit_date = git(gdir, "log", "-1", "--format=%cI", sha).strip()
        agg = dict.fromkeys(COUNTERS, 0)
        n_py = n_parsed = n_failed = n_tc_fallback = 0
        fail_reasons: dict[str, int] = {}
        for blob, path in tree_entries(gdir, sha):
            if not path.endswith(".py") or EXCLUDE_DIRS.intersection(path.split("/")):
                continue
            n_py += 1
            if blob not in cache:
                r = count_source(blobs.read(blob))
                cache[blob] = r
            r = cache[blob]
            if not r["parsed"]:
                n_failed += 1
                fail_reasons[r["reason"]] = fail_reasons.get(r["reason"], 0) + 1
                continue
            n_parsed += 1
            n_tc_fallback += 0 if r["type_comments"] else 1
            for key, v in r["counts"].items():
                agg[key] += v
        root_files = {p: blobs.read(b) for b, p in tree_entries(gdir, sha, recursive=False)
                      if p in ("pyproject.toml", "setup.cfg", "setup.py")}
        rows.append({"repo": repo, "snapshot": label, "sha": sha, "commit_date": commit_date,
                     "n_py": n_py, "n_parsed": n_parsed, "n_failed": n_failed,
                     "n_type_comment_fallback": n_tc_fallback, "fail_reasons": fail_reasons,
                     "requires_python": requires_python(root_files), "counts": agg,
                     "carried_forward": False})
    blobs.close()
    return rows


def main() -> int:
    repos = sorted(p for p in REPOS.glob("*.git") if p.is_dir())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    print(f"python {sys.version.split()[0]} | {len(repos)} repositories | {len(quarters())} quarters + HEAD")
    with ProcessPoolExecutor(max_workers=6) as pool, OUT.open("w", encoding="utf-8") as fh:
        for rows in pool.map(scan_repo, map(str, repos)):
            for r in rows:
                fh.write(json.dumps(r) + "\n")
            live = [r for r in rows if not r["carried_forward"]]
            if rows:
                print(f"  {rows[0]['repo']:32s} snapshots={len(rows):3d} distinct={len(live):3d} "
                      f"py@HEAD={rows[-1]['n_py']:5d} parse-fail@first={rows[0]['n_failed']}/{rows[0]['n_py']}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
