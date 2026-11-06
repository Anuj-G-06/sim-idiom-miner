"""Who wrote each idiom instance: the flow and the stock of docs/12-corpus-analysis.md.

**Flow.** What a commit writes. For every .py file, its versions are walked in first-parent order,
and a version's count of an idiom form is the median, over the rule runs that have a rule for that
idiom and form, of the run's matches. A rise from the file's previous version is credited to the
commit that made it. A merge on the main line is credited to the commits it brought in that
changed the file (authorship.merge_label: their label, or `mixed` when they disagree). Each row
carries the commit's floor filled by elig.floor_missing_policy, and the declared floor alone for
the check on declared floors (docs/12). A file deleted away starts again from zero. A file renamed
in starts from what the old path held just before (measure reads history with git's rename
detection, -M), so a move is credited only with what it changes. A version the scan has no row
for (one before the window's last, or one whose text could not be read) has an unknown count, and
no rise is credited across it: the next version only sets the count to compare against. Every
version of a path that Windows Defender blocked once is unknown (hits.by_version, #64). Only
commits from the analysis window are written out; earlier history only sets the counts the
window starts from.

**Stock.** Who holds the code at the pin. Each consensus span of the IdiomBench wild build belongs
to the most recent commit among those that last changed its lines (`git blame`), the rule of
5 November: "if that area is edited in next commit by a different person then it would be
attributed to them".

    python -m sim_miner.profile.authors flow  --rules-root DIR --authorship DIR
    python -m sim_miner.profile.authors stock --authorship DIR --workers 8

Both write Parquet under data/processed/corpus/. Labels come from docs/09's tiers 1 and 2, read
from the collector's commit rows (scripts/collect_authorship.py); names and e-mails never leave
this module (#46).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import statistics
import subprocess
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from .. import paths
from ..benchmark.hits import by_version
from ..corpus.authorship import label, load_params, merge_label
from .run import catalogue_versions, index, load_meta

OUT = paths.PROCESSED / "corpus"
WINDOW_START = dt.datetime(2020, 1, 1, tzinfo=dt.timezone.utc).timestamp()


def _rows(path: Path, spans) -> list[dict]:
    out = []
    with path.open("rb") as fh:
        for start, end in spans:
            fh.seek(start)
            out.extend(json.loads(line) for line in fh.read(end - start).splitlines() if line.strip())
    return out


def covering(meta: dict) -> dict[tuple[str, str], dict[str, set[str]]]:
    """(idiom, form) -> run -> its rule ids for that idiom and form, for forms new and old."""
    cov: dict[tuple[str, str], dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for run, rules in meta.items():
        for rule_id, m in rules.items():
            if m.form in ("new", "old"):
                cov[(m.idiom, m.form)][run].add(rule_id)
    return cov


def version_counts(hits: dict, cov) -> dict[tuple[str, str], float]:
    """One file version's count per (idiom, form): the median over the runs covering it."""
    out = {}
    for key, runs in cov.items():
        per_run = [sum(hits.get(run, {}).get(rule, 0) for rule in rules) for run, rules in runs.items()]
        m = statistics.median(per_run)
        if m:
            out[key] = m
    return out


def commit_labels(rows: list[dict], P: dict) -> tuple[dict[str, str], dict[str, list[tuple[set, str]]]]:
    """Each collected commit's label, and per main-line merge the (paths, label) of what it brought in."""
    own, by_merge = {}, defaultdict(list)
    for r in rows:
        lab = label(r, P)["label"]
        own[r["commit_sha"]] = lab
        if r.get("via_merge"):
            by_merge[r["via_merge"]].append((set(r.get("py_paths") or ()), lab))
    return own, by_merge


def filled_floors(commits: list[dict]) -> dict[str, int | None]:
    """Each commit's floor under elig.floor_missing_policy (fill_from_known), in first-parent order.

    A commit with no declared floor takes the floor before it, commits before the first declaration
    take the first declared floor, and a project that never declares stays unknown.
    """
    ordered = sorted(commits, key=lambda c: c["commit_order"])
    first = next((c["python_floor_key"] for c in ordered if c.get("python_floor_key") is not None), None)
    out, last = {}, None
    for c in ordered:
        if c.get("python_floor_key") is not None:
            last = c["python_floor_key"]
        out[c["commit_sha"]] = last if last is not None else first
    return out


def flow_repo(name: str, files: list[dict], commits: list[dict], removals: list[dict], hits: list[dict],
              collected: list[dict], cov, introduced: dict, P: dict) -> list[dict]:
    order = {c["commit_sha"]: c for c in commits}
    filled = filled_floors(commits)
    own, by_merge = commit_labels(collected, P)
    counts = {k: version_counts(h, cov) for k, h in by_version(hits).items()}
    removed_at = defaultdict(list)
    for r in removals:
        if r["commit_sha"] in order:
            removed_at[r["file_path"]].append(order[r["commit_sha"]]["commit_order"])
    # (commit, new path) -> the old path, for each file renamed in at that commit
    renamed_from = {(r["commit_sha"], r["renamed_to"]): r["file_path"]
                    for r in removals if r.get("how") == "renamed" and r.get("renamed_to")}
    versions = defaultdict(list)
    for f in files:
        c = order.get(f["commit_sha"])
        if c is not None:
            versions[f["file_path"]].append(c["commit_order"])
    by_order = {c["commit_order"]: c for c in commits}

    def held_before(path: str, o: int):
        """`path`'s count at its last version before commit order o; None when unknown."""
        before = [x for x in versions.get(path, ()) if x < o]
        return counts.get((by_order[max(before)]["commit_sha"], path)) if before else None

    gained: dict[tuple, float] = defaultdict(float)
    for path, orders in versions.items():
        prev, last = {}, None  # prev None: the previous version's count is unknown
        cuts = sorted(removed_at.get(path, ()))
        for o in sorted(orders):
            if last is not None and any(last < x <= o for x in cuts):
                prev = {}  # deleted or renamed away in between: the path starts again
            c = by_order[o]
            old = renamed_from.get((c["commit_sha"], path))
            if old is not None:
                prev = held_before(old, o)  # renamed in: it starts from what the old path held
            now = counts.get((c["commit_sha"], path))  # None: no scan row for this version
            if now is not None and prev is not None and c["committer_timestamp"] >= WINDOW_START:
                if c.get("is_merge"):
                    who = merge_label([lab for ps, lab in by_merge.get(c["commit_sha"], []) if path in ps]) \
                        or "merge, unattributed"
                else:
                    who = own.get(c["commit_sha"], "not collected")
                for key in set(now) | set(prev):
                    rise = now.get(key, 0) - prev.get(key, 0)
                    if rise > 0:
                        gained[(c["commit_sha"], who, key[0], key[1])] += rise
            prev, last = now, o
    def allowed(floor, version):
        return None if floor is None or version is None else floor >= version

    out = []
    for (sha, who, idiom, form), n in gained.items():
        c = order[sha]
        version, declared, floor = introduced.get(idiom), c.get("python_floor_key"), filled[sha]
        out.append({"full_name": name, "commit_sha": sha,
                    "month": dt.datetime.fromtimestamp(c["committer_timestamp"], dt.timezone.utc).strftime("%Y-%m"),
                    "label": who, "idiom": idiom, "form": form, "introduced": version,
                    "floor": floor, "allowed": allowed(floor, version),
                    "floor_declared": declared, "allowed_declared": allowed(declared, version),
                    "instances": n})
    return out


def flow(rules_root: Path, authorship: Path) -> Path:
    import pandas as pd  # noqa: PLC0415

    meta, _ = load_meta(rules_root, paths.IDIOMS_DIR)
    cov = covering(meta)
    introduced = catalogue_versions(paths.IDIOMS_DIR)
    P = load_params()
    tables = {"files": paths.FILES, "commits": paths.REPO_COMMITS, "removals": paths.FILE_REMOVALS,
              "hits": paths.HITS, "collected": authorship / "commits.jsonl"}
    spans = {k: index(p) for k, p in tables.items()}
    names = sorted(spans["commits"])
    OUT.mkdir(parents=True, exist_ok=True)
    parts = []
    for i, name in enumerate(names, 1):
        rows = {k: _rows(tables[k], spans[k].get(name, [])) for k in tables}
        parts.extend(flow_repo(name, rows["files"], rows["commits"], rows["removals"], rows["hits"],
                               rows["collected"], cov, introduced, P))
        if i % 100 == 0:
            print("  flow %4d/%d repositories, %d rows" % (i, len(names), len(parts)), flush=True)
    dest = OUT / "flow.parquet"
    pd.DataFrame(parts).to_parquet(dest, index=False)
    print("  wrote %s: %d rows" % (dest, len(parts)), flush=True)
    return dest


# ---- stock ------------------------------------------------------------------------------------


_HEADER = re.compile(r"^([0-9a-f]{40}) \d+ (\d+)")


def _blame(job) -> list[dict]:
    """The commit that last changed each line of one file at the pin, then each span's latest.

    --line-porcelain repeats the full header before every line: "<sha> <orig> <final>", then
    fields such as committer-time, then the line itself after a tab.
    """
    full_name, sha, path, spans = job
    repo = paths.CACHE / full_name.replace("/", "__")
    p = subprocess.run(["git", "-C", str(repo), "blame", "--line-porcelain", sha, "--", path],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        return [{**s, "last_sha": None, "last_time": None} for s in spans]
    line_commit, line_time = {}, {}
    current, final, when = None, None, None
    for line in p.stdout.splitlines():
        m = _HEADER.match(line)
        if m:
            current, final, when = m.group(1), int(m.group(2)), None
        elif line.startswith("committer-time "):
            when = int(line.split()[1])
        elif line.startswith("\t") and final is not None:
            line_commit[final], line_time[final] = current, when
    out = []
    for s in spans:
        lines = [n for n in range(s["line_start"], s["line_end"] + 1) if n in line_commit]
        best = max(lines, key=lambda n: line_time.get(n) or 0) if lines else None
        out.append({**s, "last_sha": line_commit.get(best), "last_time": line_time.get(best)})
    return out


def stock(authorship: Path, workers: int) -> Path:
    import pandas as pd  # noqa: PLC0415

    keep = ["instance_id", "repo", "commit_sha", "file_path", "line_start", "line_end", "idiom_id", "form",
            "consensus", "allowed_at_pin"]
    # Only consensus matches of a legacy or modern form, filtered as each file is read.
    wanted = [("consensus", "==", True), ("form", "in", ["modern", "legacy"])]
    wild = pd.concat([pd.read_parquet(f, columns=keep, filters=wanted)
                      for f in sorted((paths.PROCESSED / "hf" / "wild").glob("*.parquet"))])
    jobs = [(repo, sha, path, g[["instance_id", "repo", "file_path", "line_start", "line_end", "idiom_id", "form",
                                 "allowed_at_pin"]].to_dict("records"))
            for (repo, sha, path), g in wild.groupby(["repo", "commit_sha", "file_path"], sort=False)]
    print("  stock: %d spans in %d files" % (len(wild), len(jobs)), flush=True)
    rows = []
    with ProcessPoolExecutor(workers) as pool:
        futures = [pool.submit(_blame, j) for j in jobs]
        for n, f in enumerate(as_completed(futures), 1):
            rows.extend(f.result())
            if n % 20000 == 0:
                print("  blamed %d/%d files" % (n, len(jobs)), flush=True)
    df = pd.DataFrame(rows)
    P = load_params()
    labels = {}
    for name, spans in index(authorship / "commits.jsonl").items():
        own, _ = commit_labels(_rows(authorship / "commits.jsonl", spans), P)
        labels.update(own)
    df["last_label"] = df["last_sha"].map(labels).fillna("not collected")
    df["last_month"] = pd.to_datetime(df["last_time"], unit="s", utc=True).dt.strftime("%Y-%m")
    dest = OUT / "stock.parquet"
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_parquet(dest, index=False)
    print("  wrote %s: %d spans" % (dest, len(df)), flush=True)
    return dest


def main(argv: list[str] | None = None) -> int:
    os.environ["GIT_CEILING_DIRECTORIES"] = str(paths.CACHE.resolve())
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("flow")
    f.add_argument("--rules-root", default=str(paths.RULES))
    f.add_argument("--authorship", default=str(paths.INTERIM / "corpus-authorship"))
    s = sub.add_parser("stock")
    s.add_argument("--authorship", default=str(paths.INTERIM / "corpus-authorship"))
    s.add_argument("--workers", type=int, default=8)
    a = ap.parse_args(argv)
    if a.cmd == "flow":
        flow(Path(a.rules_root), Path(a.authorship))
    else:
        stock(Path(a.authorship), a.workers)
    return 0


if __name__ == "__main__":
    sys.exit(main())
