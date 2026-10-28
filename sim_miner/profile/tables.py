"""Run 1's analysis tables, from `sim profile`'s output.

    python -m sim_miner.profile.tables  ->  data/processed/profile/tables/

notebooks/run1_profile.ipynb reads these rather than the profile tables:
timeline.jsonl holds every repository at every commit that changed its
Python, too much to load whole, so it is streamed once here into month-end
projections. Each file is a projection of the profile tables, with no
number added by hand:

    summary.json          one row: the corpus and its checks in totals
    corpus_monthly.csv    month: repositories, .py files and SLOC alive
    idiom_monthly.csv     (month, run, idiom): repositories using it, by status
    repos.csv             one row per repository over its whole history
    repo_runs.csv         (repository, run): hits at the pin by status
    idioms.csv            (run, idiom): repositories that ever had it, and at the pin
    rules.csv             (run, rule): where it fired
    repo_months.csv       (repository, month): its state at month end
    repo_month_hits.csv   (repository, month, run): its hits by status at month end
    pep_use.csv           (repository, month, run, idiom): where its new or old form
                          appears in or leaves the code, as 0/1 flags

Months follow `month_deltas` in run.py: a commit's month is its committer
date's, a date that runs backwards joins the month before it, and a
repository's last state runs on to the end of the series.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

from .. import paths
from .run import _month

STATUS = ("modern", "legacy", "ahead", "no_floor")


def _label(mi: int) -> str:
    return "%04d-%02d" % (mi // 12, mi % 12 + 1)


def _rows(path: Path):
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                yield json.loads(line)


def _slim(r: dict) -> dict:
    """What these tables read from a timeline row; the per-status idiom detail is left behind."""
    return {"committer_date": r.get("committer_date"), "author_date": r["author_date"],
            "alive_files": r["alive_files"], "alive_sloc": r["alive_sloc"],
            "python_floor": r.get("python_floor"),
            "runs": {run: {"status": v["status"], "forms": v.get("forms", {})}
                     for run, v in r["runs"].items()}}


def _add_point(points: list, r: dict) -> None:
    mi = _month(r.get("committer_date") or r["author_date"])
    if points and mi <= points[-1][0]:  # same month, or a date running backwards
        points[-1] = (points[-1][0], r)
    else:
        points.append((mi, r))


def month_ends(rows) -> list[tuple[int, dict]]:
    """(month, the state at its end) for each month a repository changed."""
    points: list[tuple[int, dict]] = []
    for r in rows:
        _add_point(points, r)
    return points


def _by_repo(path: Path):
    """(repository, its month ends) from timeline.jsonl, which holds each one's rows together.

    Only month-end rows are kept, slimmed: zulip has tens of thousands of rows
    at about 20 KB each once loaded.
    """
    name, points = None, []
    for r in _rows(path):
        if r["full_name"] != name:
            if points:
                yield name, points
            name, points = r["full_name"], []
        _add_point(points, _slim(r))
    if points:
        yield name, points


def form_events(points) -> list[tuple]:
    """(month, run, idiom, new, old) wherever an idiom's new or old form appears or leaves.

    The flags say whether any hit of a rule matching that form is alive at the
    month's end. Written only where a flag changes; the state holds until the
    next row, and a repository's last state runs on.
    """
    out, prev = [], {}
    for mi, r in points:
        for run, v in r["runs"].items():
            now = {i: (int(f[0] > 0), int(f[1] > 0)) for i, f in v.get("forms", {}).items()}
            was = prev.get(run, {})
            for idiom in sorted(set(now) | set(was)):
                flags = now.get(idiom, (0, 0))
                if flags != was.get(idiom, (0, 0)):
                    out.append((_label(mi), run, idiom, *flags))
            prev[run] = {i: f for i, f in now.items() if f != (0, 0)}
    return out


def add_corpus_deltas(points, deltas: dict) -> None:
    """One repository's month ends, as changes to the corpus's repositories, files and SLOC."""
    prev = (0, 0, 0)
    for mi, r in points:
        now = (1 if r["alive_files"] else 0, r["alive_files"], r["alive_sloc"])
        d = deltas.setdefault(mi, [0, 0, 0])
        for k in range(3):
            d[k] += now[k] - prev[k]
        prev = now


def corpus_rows(deltas: dict) -> list[tuple]:
    """(month, repositories, files, SLOC) for every month, each repository carried on."""
    out = []
    if deltas:
        acc = [0, 0, 0]
        for mi in range(min(deltas), max(deltas) + 1):
            for k in range(3):
                acc[k] += deltas.get(mi, (0, 0, 0))[k]
            out.append((_label(mi), *acc))
    return out


def _write_csv(path: Path, header, rows) -> int:
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        n = 0
        for row in rows:
            w.writerow(row)
            n += 1
    return n


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="sim_miner.profile.tables", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--profile", default=str(paths.PROFILE))
    ap.add_argument("--hits", default=str(paths.HITS))
    ap.add_argument("--files-manifest", default=str(paths.FILES.with_suffix(".manifest.json")))
    ap.add_argument("--out-dir", default=None, help="default: <profile>/tables")
    args = ap.parse_args(argv)
    prof = Path(args.profile)
    out = Path(args.out_dir) if args.out_dir else prof / "tables"
    out.mkdir(parents=True, exist_ok=True)

    life = list(_rows(prof / "lifetime.jsonl"))
    coverage = list(_rows(prof / "rule_coverage.jsonl"))
    runs = sorted({c["run"] for c in coverage})
    pep = {(c["run"], c["idiom_id"]): c["pep"] for c in coverage}
    n_rules = defaultdict(int)
    for c in coverage:
        n_rules[(c["run"], c["idiom_id"])] += 1

    # ---- per repository, from its timeline: month ends and corpus deltas ----
    deltas: dict[int, list[int]] = {}
    sloc_at_pin: dict[str, int] = {}
    months_rows, hits_rows, use_rows = [], [], []
    for name, points in _by_repo(prof / "timeline.jsonl"):
        add_corpus_deltas(points, deltas)
        use_rows.extend((name, *e) for e in form_events(points))
        for mi, r in points:
            label = _label(mi)
            months_rows.append((name, label, r["alive_files"], r["alive_sloc"], r["python_floor"] or ""))
            for run in runs:
                v = r["runs"][run]["status"]
                hits_rows.append((name, label, run, *v))
        sloc_at_pin[name] = points[-1][1]["alive_sloc"] if points else 0

    n = {}
    n["corpus_monthly.csv"] = _write_csv(out / "corpus_monthly.csv",
                                         ("month", "repos", "files", "sloc"), corpus_rows(deltas))
    n["repo_months.csv"] = _write_csv(out / "repo_months.csv",
                                      ("full_name", "month", "files", "sloc", "floor"), months_rows)
    n["repo_month_hits.csv"] = _write_csv(out / "repo_month_hits.csv",
                                          ("full_name", "month", "run", *STATUS), hits_rows)
    n["pep_use.csv"] = _write_csv(out / "pep_use.csv",
                                  ("full_name", "month", "run", "idiom", "new", "old"), use_rows)

    # ---- the corpus by month, per idiom: profile's monthly table, long -------
    def idiom_rows():
        for m in _rows(prof / "monthly.jsonl"):
            for idiom, v in sorted(m["idioms"].items()):
                if v[4]:
                    yield (m["month"], m["run"], idiom, *v)
    n["idiom_monthly.csv"] = _write_csv(out / "idiom_monthly.csv",
                                        ("month", "run", "idiom", *STATUS, "any"), idiom_rows())

    # ---- throughout: repositories, runs per repository, idioms ---------------
    repos = []
    for x in life:
        v = x.get("verify") or {}
        repos.append((x["full_name"], x["first_date"], x["pin_date"], x["commits"],
                      x["commits_changing_py"], x["paths_ever"], x["paths_at_pin"],
                      x["removals"], x["pin_floor"] or "", sloc_at_pin.get(x["full_name"], 0),
                      v.get("checked", 0), v.get("wrong", 0),
                      int(bool(x.get("pin_matches_tree"))), int(bool(x.get("hits_scanned")))))
    n["repos.csv"] = _write_csv(out / "repos.csv", (
        "full_name", "first_date", "pin_date", "commits", "commits_changing_py", "paths_ever",
        "paths_at_pin", "removals", "pin_floor", "sloc_at_pin", "verify_checked", "verify_wrong",
        "pin_matches_tree", "hits_scanned"), repos)

    n["repo_runs.csv"] = _write_csv(out / "repo_runs.csv", (
        "full_name", "run", *STATUS, "idioms_at_pin", "idioms_ever", "rules_fired_ever", "rules"),
        ((x["full_name"], run, *x["runs"][run]["hits_at_pin"], x["runs"][run]["idioms_at_pin"],
          x["runs"][run]["idioms_ever"], x["runs"][run]["rules_fired_ever"], x["runs"][run]["rules"])
         for x in life for run in runs))

    agg: dict = defaultdict(lambda: {"ever": 0, "pin": 0, "pin_s": [0, 0, 0, 0],
                                     "hits": [0, 0, 0, 0], "first": None})
    for x in life:
        for run in runs:
            for idiom, rec in x["runs"][run]["idioms"].items():
                a = agg[(run, idiom)]
                a["ever"] += 1
                at = rec.get("at_pin") or [0, 0, 0, 0]
                if any(at):
                    a["pin"] += 1
                for s in range(4):
                    a["pin_s"][s] += 1 if at[s] else 0
                    a["hits"][s] += at[s]
                if rec.get("first_date") and (a["first"] is None or rec["first_date"] < a["first"]):
                    a["first"] = rec["first_date"]
    keys = sorted(set(n_rules) | set(agg))
    n["idioms.csv"] = _write_csv(out / "idioms.csv", (
        "run", "idiom", "pep", "rules", "repos_ever", "repos_at_pin",
        *("repos_at_pin_" + s for s in STATUS), *("hits_at_pin_" + s for s in STATUS),
        "first_date"),
        ((run, idiom, pep.get((run, idiom)) or "", n_rules.get((run, idiom), 0),
          agg[(run, idiom)]["ever"], agg[(run, idiom)]["pin"], *agg[(run, idiom)]["pin_s"],
          *agg[(run, idiom)]["hits"], agg[(run, idiom)]["first"] or "") for run, idiom in keys))

    n["rules.csv"] = _write_csv(out / "rules.csv", (
        "run", "rule_id", "idiom", "pep", "modern_from", "legacy_from", "form", "versions_fired",
        "repos_fired", "repos_at_pin", "hits_at_pin"),
        ((c["run"], c["rule_id"], c["idiom_id"] or "", c["pep"] or "",
          c["modern_from"] or "", c["legacy_from"] or "", c.get("form") or "", c["versions_fired"],
          c["repos_fired"], c["repos_at_pin"], c["hits_at_pin"]) for c in coverage))

    # ---- one row of totals ---------------------------------------------------
    manifest = json.loads(Path(args.files_manifest).read_text(encoding="utf-8"))
    hits_path = Path(args.hits)
    with hits_path.open("rb") as fh:
        scanned = sum(1 for line in fh if line.strip())
    rules_used = json.loads(hits_path.with_name(hits_path.stem + ".rules.json")
                            .read_text(encoding="utf-8"))
    summary = {
        "repos": len(life),
        "failed": sum(1 for d in manifest["repos_done"] if "error" in d),
        "file_versions": sum(d.get("file_rows", 0) for d in manifest["repos_done"]),
        "versions_scanned": scanned,
        "commits": sum(x["commits"] for x in life),
        "commits_changing_py": sum(x["commits_changing_py"] for x in life),
        "paths_ever": sum(x["paths_ever"] for x in life),
        "paths_at_pin": sum(x["paths_at_pin"] for x in life),
        "removals": sum(x["removals"] for x in life),
        "first_date": min(x["first_date"] for x in life if x["first_date"]),
        "last_pin_date": max(x["pin_date"] for x in life if x["pin_date"]),
        "runs": len(rules_used),
        "rules": sum(r["rules"] for r in rules_used.values()),
        "verify_checked": sum((x.get("verify") or {}).get("checked", 0) for x in life),
        "verify_wrong": sum((x.get("verify") or {}).get("wrong", 0) for x in life),
        "verify_floor_checked": sum((x.get("verify") or {}).get("floor_checked", 0) for x in life),
        "verify_floor_wrong": sum((x.get("verify") or {}).get("floor_wrong", 0) for x in life),
        "pin_mismatch": sum(1 for x in life if not x.get("pin_matches_tree")),
        "not_scanned": sum(1 for x in life if not x.get("hits_scanned")),
        "unordered_rows": sum(x.get("unordered_rows", 0) for x in life),
    }
    (out / "summary.json").write_text(json.dumps([summary], indent=1) + "\n", encoding="utf-8")

    for name, k in sorted(n.items()):
        print("  %-22s %8d rows %9.1f KB" % (name, k, (out / name).stat().st_size / 1024))
    print("  wrote %s" % out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
