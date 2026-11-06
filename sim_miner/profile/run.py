"""Run 1's analysis tables, from measure's four tables and the hits scan.

    sim profile  ->  data/processed/profile/
        timeline.jsonl       per time: each repository at every commit where it changed
        lifetime.jsonl       throughout: one row per repository, over its whole history
        monthly.jsonl        the corpus by calendar month, one row per (month, run)
        rule_coverage.jsonl  one row per (run, rule): where it fired

Definitions are in docs/08-run-1.md. Each input table holds a repository's
rows together, so they are indexed by byte offset and read one repository at
a time; nothing holds the corpus in memory.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import random
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

import yaml

from .. import paths
from ..benchmark.hits import by_version, newest_folders
from ..corpus.content import read_many
from ..corpus.floor import build_timeline
from ..corpus.measure import MANIFESTS, _source_reading, ci_tracked_paths
from ..corpus.version import pack, pack_or_none, parse
from .timeline import RuleMeta, rebuild

_NAME = re.compile(rb'^\{"full_name": "([^"]+)"')


def index(path: Path) -> dict[str, list[tuple[int, int]]]:
    """full_name -> the byte spans of its rows. Every table writes full_name first."""
    spans: dict[str, list[tuple[int, int]]] = defaultdict(list)
    if not path.exists():
        return spans
    pos = 0
    with path.open("rb") as fh:
        for line in fh:
            m = _NAME.match(line)
            if m:
                s = spans[m.group(1).decode("utf-8")]
                if s and s[-1][1] == pos:
                    s[-1] = (s[-1][0], pos + len(line))
                else:
                    s.append((pos, pos + len(line)))
            pos += len(line)
    return spans


def read(path: Path, spans) -> list[dict]:
    out = []
    with path.open("rb") as fh:
        for start, end in spans:
            fh.seek(start)
            out.extend(json.loads(l) for l in fh.read(end - start).splitlines() if l.strip())
    return out


def _key(v):
    if v is None:
        return None
    if not isinstance(v, str):  # YAML reads an unquoted 3.10 as the float 3.1
        raise ValueError("version %r must be quoted" % (v,))
    return pack(parse(v))


def catalogue_versions(catalogue_dir) -> dict[str, int]:
    """idiom_id -> packed version that introduced it, from the idiom catalogue's JSON files."""
    out: dict[str, int] = {}
    for f in sorted(Path(catalogue_dir).glob("*.json")) if catalogue_dir else []:
        for d in json.loads(f.read_text(encoding="utf-8")):
            if d.get("introduced_in"):
                out[d["idiom_id"]] = _key(str(d["introduced_in"]))
    return out


def _form(idiom: str, modern_from, legacy_from, introduced: dict[str, int]) -> str:
    """The new form starts at the PEP's version; the old form is superseded there."""
    v = introduced.get(idiom)
    if v is not None and modern_from == v:
        return "new"
    if v is not None and legacy_from == v:
        return "old"
    return "other"


def load_meta(rules_root, catalogue_dir=None) -> tuple[dict, dict]:
    """run -> rule_id -> RuleMeta, from the folders the hits scan used, and their fingerprints."""
    introduced = catalogue_versions(catalogue_dir)
    meta, prints = {}, {}
    for run, folder in newest_folders(rules_root).items():
        files = sorted(folder.glob("*.yml"))
        prints[run] = hashlib.sha256(b"".join(f.read_bytes() for f in files)).hexdigest()
        meta[run] = {}
        for f in files:
            doc = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
            m = doc.get("metadata") or {}
            idiom = m.get("idiom_id") or f.stem
            modern, legacy = _key(m.get("modern_from")), _key(m.get("legacy_from"))
            meta[run][doc.get("id") or f.stem] = RuleMeta(
                idiom, m.get("pep"), modern, legacy, _form(idiom, modern, legacy, introduced))
    return meta, prints


def floor_in_tree(repo_dir: Path, sha: str, sources: list[str]) -> int | None:
    """The floor one commit's own files declare, read and resolved afresh.

    Independent of the walk in measure.floor_history, which carries floors
    forward from commit to commit: this reads every source at `sha` alone. It
    shares only the parsing of a single file.
    """
    texts = read_many(repo_dir, [(sha, p) for p in sources])
    when = dt.datetime(2000, 1, 1, tzinfo=dt.timezone.utc)
    timeline = build_timeline([_source_reading(p, texts.get((sha, p)), when) for p in sources])
    return pack_or_none(timeline[-1].floor) if timeline else None


def verify(repo_dir: Path, rows: list[dict], k: int, seed: str) -> dict:
    """Alive counts against `git ls-tree`, and stored floors against the commit's own files.

    Both at the pin and k seeded-random commits. Ground truth for files, not
    measure's running py_files_total, which over-counts where a file changes
    only inside a merge; `-z` so a path git would quote, such as a non-ASCII
    name, is counted rather than read as not ending in .py. Ground truth for
    floors is criterion B4: what that first-parent commit's own files declare
    (#34).
    """
    empty = {"checked": 0, "wrong": 0, "examples": [],
             "floor_checked": 0, "floor_wrong": 0, "floor_examples": []}
    if not rows or not (repo_dir / ".git").exists():
        return empty
    picks = rows[-1:] + random.Random(seed).sample(rows[:-1], min(k, len(rows) - 1))
    sources = list(MANIFESTS) + [p for p in ci_tracked_paths(repo_dir) if p not in MANIFESTS]
    wrong, floor_wrong = [], []
    for r in picks:
        out = subprocess.run(
            ["git", "-C", str(repo_dir), "ls-tree", "-r", "-z", "--name-only", r["commit_sha"]],
            capture_output=True).stdout.decode("utf-8", "replace")
        truth = sum(1 for p in out.split("\0") if p.endswith(".py"))
        if truth != r["alive_files"]:
            wrong.append([r["commit_sha"], r["alive_files"], truth])
        declared = floor_in_tree(repo_dir, r["commit_sha"], sources)
        if declared != r.get("python_floor_key"):
            floor_wrong.append([r["commit_sha"], r.get("python_floor_key"), declared])
    return {"checked": len(picks), "wrong": len(wrong), "examples": wrong[:3],
            "floor_checked": len(picks), "floor_wrong": len(floor_wrong),
            "floor_examples": floor_wrong[:3]}


def _month(date: str | None) -> int | None:
    return int(date[:4]) * 12 + int(date[5:7]) - 1 if date else None


def _snapshot(row) -> set:
    """What a month-end state contributes to the corpus counts."""
    out = {("alive",)} if row["alive_files"] else set()
    for run, r in row["runs"].items():
        for idiom, vec in r["idioms"].items():
            out.add((run, idiom, 4))
            out.update((run, idiom, s) for s in range(4) if vec[s])
    return out


class MonthPoints:
    """One repository's month-end states, fed a timeline row at a time."""

    def __init__(self) -> None:
        self.points: list[tuple[int, set]] = []

    def add(self, r) -> None:
        mi = _month(r.get("committer_date") or r["author_date"])
        if self.points and mi <= self.points[-1][0]:  # same month, or a date running backwards
            self.points[-1] = (self.points[-1][0], _snapshot(r))
        else:
            self.points.append((mi, _snapshot(r)))

    def into(self, deltas) -> int | None:
        """Add the states to `deltas` as +1 / -1 at their change months; returns the first month.

        The last state runs on to the end of the series, so a repository whose
        last commit was years ago still counts with the code it was left with.
        """
        for k, (mi, snap) in enumerate(self.points):
            nxt = self.points[k + 1][0] if k + 1 < len(self.points) else None
            for e in snap:
                deltas[(mi, e)] += 1
                if nxt is not None:
                    deltas[(nxt, e)] -= 1
        return self.points[0][0] if self.points else None


def month_deltas(rows, deltas) -> int | None:
    """Add one repository's month-end states to `deltas`; see MonthPoints."""
    points = MonthPoints()
    for r in rows:
        points.add(r)
    return points.into(deltas)


def monthly_rows(deltas, runs) -> list[dict]:
    if not deltas:
        return []
    months = sorted({mi for mi, _e in deltas})
    by_month = defaultdict(list)
    for (mi, e), d in deltas.items():
        by_month[mi].append((e, d))
    running: dict = defaultdict(int)
    out = []
    for mi in range(months[0], months[-1] + 1):
        for e, d in by_month.get(mi, ()):
            running[e] += d
        label = "%04d-%02d" % (mi // 12, mi % 12 + 1)
        for run in runs:
            idioms = defaultdict(lambda: [0, 0, 0, 0, 0])
            for e, n in running.items():
                if len(e) == 3 and e[0] == run and n:
                    idioms[e[1]][e[2]] = n
            # Sorted: the snapshot sets give a different order in every process.
            out.append({"month": label, "run": run, "repos_alive": running[("alive",)],
                        "idioms": dict(sorted(idioms.items()))})
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="sim_miner.profile.run", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repos", default=str(paths.REPOS))
    ap.add_argument("--commits", default=str(paths.REPO_COMMITS))
    ap.add_argument("--files", default=str(paths.FILES))
    ap.add_argument("--removals", default=str(paths.FILE_REMOVALS))
    ap.add_argument("--hits", default=str(paths.HITS))
    ap.add_argument("--rules-root", default=str(paths.RULES))
    ap.add_argument("--catalogue", default=str(paths.LANGUAGE_DIR / "idioms"),
                    help="idiom catalogue, for which form of its idiom each rule matches")
    ap.add_argument("--out-dir", default=str(paths.PROFILE))
    ap.add_argument("--cache", default=str(paths.CACHE))
    ap.add_argument("--verify", type=int, default=3,
                    help="random commits per repository checked against git ls-tree, beside the pin")
    args = ap.parse_args(argv)

    meta, prints = load_meta(args.rules_root, args.catalogue)
    scanned = Path(args.hits).with_name(Path(args.hits).stem + ".rules.json")
    if scanned.exists():
        used = {k: v["sha256"] for k, v in json.loads(scanned.read_text(encoding="utf-8")).items()}
        changed = sorted(k for k in used if prints.get(k) != used[k])
        if changed:
            print("  WARNING rules changed since the hits scan: %s" % ", ".join(changed))
    runs = sorted(meta)

    tables = {k: Path(getattr(args, k)) for k in ("commits", "files", "removals", "hits")}
    idx = {k: index(p) for k, p in tables.items()}
    repo_rows = [json.loads(l)
                 for l in Path(args.repos).read_text(encoding="utf-8").splitlines() if l.strip()]
    names = [r["full_name"] for r in repo_rows]
    pinned_files = {r["full_name"]: r.get("files") for r in repo_rows}
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    deltas: dict = defaultdict(int)
    coverage = {run: {rule: {"versions_fired": 0, "repos_fired": 0, "repos_at_pin": 0,
                             "hits_at_pin": 0} for rule in meta[run]} for run in runs}
    unscanned = []
    with (out_dir / "timeline.jsonl").open("w", encoding="utf-8") as tl, \
         (out_dir / "lifetime.jsonl").open("w", encoding="utf-8") as lt:
        for i, name in enumerate(names, 1):
            if name not in idx["hits"]:
                unscanned.append(name)
            got = {k: read(tables[k], idx[k].get(name, [])) for k in tables}
            hits = by_version(got["hits"])
            paths_unread = len({h["file_path"] for h in got["hits"] if h.get("unread")})
            # Each row is written as it is made, keeping only what verify and
            # the monthly series need: a long history is never held whole.
            rows, points = [], MonthPoints()

            def emit(r):
                tl.write(json.dumps(r) + "\n")
                rows.append({"commit_sha": r["commit_sha"], "alive_files": r["alive_files"],
                             "python_floor_key": r["python_floor_key"]})
                points.add(r)

            _, life = rebuild(name, got["commits"], got["files"], got["removals"], hits, meta,
                              emit=emit)
            del got
            life["hits_scanned"] = name in idx["hits"]
            life["paths_unread"] = paths_unread  # left out whole: Defender blocked a version (#64)
            life["pin_matches_tree"] = life["paths_at_pin"] == pinned_files.get(name)
            life["verify"] = verify(Path(args.cache) / name.replace("/", "__"), rows,
                                    args.verify, name)
            lt.write(json.dumps(life) + "\n")
            points.into(deltas)
            for run in runs:
                fired = defaultdict(int)
                for h in hits.values():
                    for rule in h.get(run, {}):
                        fired[rule] += 1
                for rule, n in fired.items():
                    c = coverage[run].setdefault(rule, {"versions_fired": 0, "repos_fired": 0,
                                                        "repos_at_pin": 0, "hits_at_pin": 0})
                    c["versions_fired"] += n
                    c["repos_fired"] += 1
                for rule, n in life["runs"][run]["rules_at_pin"].items():
                    coverage[run][rule]["repos_at_pin"] += 1
                    coverage[run][rule]["hits_at_pin"] += n
            v = life["verify"]
            print("  %3d/%d  %-40s %6d rows  ls-tree %d/%d  floors %d/%d%s" % (
                i, len(names), name[:40], len(rows), v["checked"] - v["wrong"], v["checked"],
                v["floor_checked"] - v["floor_wrong"], v["floor_checked"],
                "" if life["pin_matches_tree"] else "  PIN != TREE"), flush=True)

    with (out_dir / "monthly.jsonl").open("w", encoding="utf-8") as fh:
        fh.writelines(json.dumps(r) + "\n" for r in monthly_rows(deltas, runs))
    with (out_dir / "rule_coverage.jsonl").open("w", encoding="utf-8") as fh:
        for run in runs:
            for rule, c in sorted(coverage[run].items()):
                m = meta[run].get(rule)
                fh.write(json.dumps({
                    "run": run, "rule_id": rule,
                    "idiom_id": m.idiom_id if m else None, "pep": m.pep if m else None,
                    "modern_from": m.modern_from if m else None,
                    "legacy_from": m.legacy_from if m else None,
                    "form": m.form if m else None, **c}) + "\n")
    if unscanned:
        print("  %d repositories have no hits rows: %s" % (len(unscanned), ", ".join(unscanned[:5])))
    print("  wrote %s" % out_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
