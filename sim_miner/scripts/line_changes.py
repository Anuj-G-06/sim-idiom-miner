"""How many lines the corpus changed in a window of time (by default the 3 years up to the pins).

    python -m sim_miner.scripts.line_changes
    python -m sim_miner.scripts.line_changes --since 2023-11-06 --until 2026-11-07 --json out.json

Two counts, from the two tables that hold line changes:

    files    measure's files.jsonl: .py files only, along each repository's first-parent line, so a
             merged branch's changes count once, at its merge commit (and its date). Split into all
             .py files, without vendored or generated files, and test files.
    churn    collect_churn's counts: every file of every non-merge commit reachable from the pin,
             at that commit's own author date (from collect_authorship's rows). Renames are not
             detected there, so a moved file counts as deleted and added.

A commit is in the window when its author date is at or after --since and before --until.
Changed lines are lines added plus lines deleted; net is added minus deleted. Each table is read
one repository at a time; nothing holds the corpus in memory.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import statistics
from collections import defaultdict
from pathlib import Path

from .. import paths
from .collect_authorship import slug


def utc(date: str) -> dt.datetime:
    """A YYYY-MM-DD date, or an ISO time, as an aware UTC datetime."""
    t = dt.datetime.fromisoformat(date)
    return (t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)).astimezone(dt.timezone.utc)


def years(since: dt.datetime, until: dt.datetime) -> list[tuple[dt.datetime, dt.datetime]]:
    """The window in 12-month steps from since; the last step ends at until."""
    out, start = [], since
    while start < until:
        end = min(start.replace(year=start.year + 1), until)
        out.append((start, end))
        start = end
    return out


def new_counts() -> dict:
    return {"lines_added": 0, "lines_deleted": 0, "commits": set(), "rows": 0}


def add(c: dict, sha: str, added: int, deleted: int) -> None:
    c["lines_added"] += added
    c["lines_deleted"] += deleted
    c["commits"].add(sha)
    c["rows"] += 1


def files_table(path: Path, since: dt.datetime, until: dt.datetime, steps: list) -> dict:
    """The .py counts from files.jsonl: {part: {repo: counts}}, and per step of the window."""
    parts = {"all .py": {}, "without vendored or generated": {}, "test files": {}}
    by_step = [new_counts() for _ in steps]
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            when = utc(r["author_date"])
            if not since <= when < until:
                continue
            added, deleted, name, sha = r["lines_added"] or 0, r["lines_deleted"] or 0, r["full_name"], r["commit_sha"]
            add(parts["all .py"].setdefault(name, new_counts()), sha, added, deleted)
            if not (r.get("is_vendored") or r.get("is_generated")):
                add(parts["without vendored or generated"].setdefault(name, new_counts()), sha, added, deleted)
            if r.get("is_test"):
                add(parts["test files"].setdefault(name, new_counts()), sha, added, deleted)
            i = next(i for i, (a, b) in enumerate(steps) if a <= when < b)
            add(by_step[i], (name, sha), added, deleted)
    return {"parts": parts, "by_step": by_step}


def churn_table(root: Path, since: dt.datetime, until: dt.datetime, steps: list) -> dict:
    """The every-file and .py counts from collect_churn, dated by collect_authorship's rows."""
    parts = {"all files": {}, ".py files": {}}
    by_step = [new_counts() for _ in steps]
    missing = []
    for part in sorted((root / "r").glob("*.churn.jsonl")):
        name_slug = part.name.removesuffix(".churn.jsonl")
        commits = root / "r" / f"{name_slug}.jsonl"
        if not commits.exists():
            missing.append(name_slug)
            continue
        dates = {}
        with commits.open(encoding="utf-8") as fh:
            for line in fh:
                r = json.loads(line)
                dates[r["commit_sha"]] = dt.datetime.fromtimestamp(r["author_timestamp"], dt.timezone.utc)
        with part.open(encoding="utf-8") as fh:
            for line in fh:
                r = json.loads(line)
                when = dates.get(r["commit_sha"])
                if when is None or not since <= when < until:
                    continue
                name, sha = r["full_name"], r["commit_sha"]
                add(parts["all files"].setdefault(name, new_counts()), sha, r["lines_added"], r["lines_deleted"])
                if r["py_files_changed"]:
                    add(parts[".py files"].setdefault(name, new_counts()), sha, r["py_lines_added"], r["py_lines_deleted"])
                i = next(i for i, (a, b) in enumerate(steps) if a <= when < b)
                add(by_step[i], (name, sha), r["lines_added"], r["lines_deleted"])
    return {"parts": parts, "by_step": by_step, "missing_commit_rows": missing}


def summary(repos: dict) -> dict:
    """Totals over repositories, and how the changed lines spread over them."""
    changed = {n: c["lines_added"] + c["lines_deleted"] for n, c in repos.items()}
    added = sum(c["lines_added"] for c in repos.values())
    deleted = sum(c["lines_deleted"] for c in repos.values())
    total = added + deleted
    ranked = sorted(changed.items(), key=lambda x: -x[1])
    values = sorted(changed.values())
    top10 = sum(v for _, v in ranked[:10])
    return {
        "repositories": len(repos),
        "commits": sum(len(c["commits"]) for c in repos.values()),
        "rows": sum(c["rows"] for c in repos.values()),
        "lines_added": added,
        "lines_deleted": deleted,
        "lines_changed": total,
        "net": added - deleted,
        "per_repository": {
            "median": statistics.median(values) if values else 0,
            "p90": values[int(0.9 * (len(values) - 1))] if values else 0,
            "max": values[-1] if values else 0,
        },
        "top_10_share": top10 / total if total else 0.0,
        "top_10": [{"full_name": n, "lines_changed": v} for n, v in ranked[:10]],
    }


def step_rows(steps: list, by_step: list) -> list[dict]:
    return [
        {"from": a.date().isoformat(), "to": b.date().isoformat(), "commits": len(c["commits"]),
         "lines_added": c["lines_added"], "lines_deleted": c["lines_deleted"],
         "lines_changed": c["lines_added"] + c["lines_deleted"]}
        for (a, b), c in zip(steps, by_step)
    ]


def report(title: str, result: dict, steps: list) -> dict:
    out = {"parts": {p: summary(repos) for p, repos in result["parts"].items()}, "by_year": step_rows(steps, result["by_step"])}
    print(f"\n== {title}")
    for p, s in out["parts"].items():
        print(f"  {p}: {s['lines_changed']:,} lines changed ({s['lines_added']:,} added, {s['lines_deleted']:,} deleted, "
              f"net {s['net']:+,}) in {s['commits']:,} commits of {s['repositories']:,} repositories")
        pr = s["per_repository"]
        print(f"    per repository: median {pr['median']:,.0f}, 90th percentile {pr['p90']:,}, most {pr['max']:,}; "
              f"the top 10 hold {s['top_10_share']:.0%}")
    print("  by year:")
    for y in out["by_year"]:
        print(f"    {y['from']} to {y['to']}: {y['lines_changed']:,} lines changed in {y['commits']:,} commits")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--since", default="2023-11-06", help="first day in the window (default: 3 years before the pins)")
    ap.add_argument("--until", default="2026-11-07", help="the day after the window (default: the day after the pins)")
    ap.add_argument("--files", type=Path, default=paths.FILES, help="measure's files.jsonl")
    ap.add_argument("--churn", type=Path, default=paths.INTERIM / "corpus-authorship",
                    help="collect_churn's and collect_authorship's output folder (with r/)")
    ap.add_argument("--json", type=Path, help="also write everything here")
    a = ap.parse_args(argv)
    since, until = utc(a.since), utc(a.until)
    steps = years(since, until)
    print(f"window: {since.date()} up to {until.date()}")

    out = {"since": a.since, "until": a.until}
    if a.files.exists():
        out["files"] = report(f"files.jsonl (.py files, first-parent line): {a.files}", files_table(a.files, since, until, steps), steps)
    else:
        print(f"\n(no {a.files}: skipped the .py count)")
    if (a.churn / "r").is_dir():
        churn = churn_table(a.churn, since, until, steps)
        out["churn"] = report(f"churn (every file, non-merge commits): {a.churn}", churn, steps)
        out["churn"]["missing_commit_rows"] = churn["missing_commit_rows"]
        if churn["missing_commit_rows"]:
            print(f"  {len(churn['missing_commit_rows'])} repositories have counts but no commit rows, so no dates: left out")
    else:
        print(f"\n(no {a.churn / 'r'}: skipped the every-file count)")
    if a.json:
        a.json.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
