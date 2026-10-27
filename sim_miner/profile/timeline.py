"""The repository as it stood at each commit, rebuilt from its file rows.

docs/08-run-1.md defines every figure here. One repository at a time: replay
its file versions and removals in first-parent commit order, keep the set of
alive paths, and write a row wherever that set changed. The rows ARE the step
function; the state between two rows is the earlier one.

Hits are judged against the floor in force at the commit, never the floor at
the pin: a form that was the right choice under a 3.8 floor did not become
legacy at that commit because the project moved to 3.10 years later.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

# Index into every status vector: [modern, legacy, ahead, no_floor].
MODERN, LEGACY, AHEAD, NO_FLOOR = range(4)


@dataclass(frozen=True)
class RuleMeta:
    idiom_id: str
    pep: str | None
    modern_from: int | None  # packed version key: 3009 for 3.9
    legacy_from: int | None
    # Which form of its idiom the rule matches, read against the idiom
    # catalogue: "new" (modern_from is the PEP's version), "old" (legacy_from
    # is), or "other" when its versions name neither.
    form: str = "new"


FORMS = ("new", "old")


def status(meta: RuleMeta, floor_key: int | None) -> int:
    """modern, legacy, ahead of the floor, or no floor declared."""
    if floor_key is None:
        return NO_FLOOR
    if meta.legacy_from is not None and floor_key >= meta.legacy_from:
        return LEGACY
    if meta.modern_from is not None and floor_key < meta.modern_from:
        return AHEAD
    return MODERN


def _judge(counts: dict[str, int], rules: dict[str, RuleMeta], floor_key):
    """Alive hits per rule -> a status vector, one per idiom, and [new, old] form hits per idiom.

    Status says whether a form suits the floor; the form split says whether
    the PEP's new form is in the code at all, which status cannot: an old form
    under a floor below the PEP is judged modern too.
    """
    vec = [0, 0, 0, 0]
    idioms: dict[str, list[int]] = {}
    forms: dict[str, list[int]] = {}
    for rule_id, n in counts.items():
        m = rules.get(rule_id)
        if m is None or n <= 0:
            continue
        s = status(m, floor_key)
        vec[s] += n
        idioms.setdefault(m.idiom_id, [0, 0, 0, 0])[s] += n
        if m.form in FORMS:
            forms.setdefault(m.idiom_id, [0, 0])[FORMS.index(m.form)] += n
    return vec, idioms, forms


def rebuild(full_name, commits, files, removals, hits, meta, emit=None):
    """(per-time rows, the throughout row) for one repository.

    `commits` are its repo_commits rows, `files` its file rows, `removals` its
    file_removals rows, `hits` maps (commit_sha, file_path) to {run: {rule: n}},
    and `meta` maps run -> rule_id -> RuleMeta. With `emit`, each per-time row
    goes to it as it is made instead of into the returned list, so a long
    history is never held whole: zulip's 72,110 commits would be about 20 KB a
    row in memory.
    """
    commits = sorted(commits, key=lambda c: c["commit_order"])
    order = {c["commit_sha"]: c["commit_order"] for c in commits}
    events: dict[int, list] = defaultdict(list)
    unordered = 0
    for f in files:
        o = order.get(f["commit_sha"])
        if o is None:
            unordered += 1
            continue
        events[o].append((1, f["file_path"], f))
    for r in removals:
        o = order.get(r["commit_sha"])
        if o is None:
            unordered += 1
            continue
        events[o].append((0, r["file_path"], None))

    runs = sorted(meta)
    alive: dict[str, tuple[dict, dict]] = {}
    counts = {run: defaultdict(int) for run in runs}
    with_hits = dict.fromkeys(runs, 0)
    sloc = 0

    def drop(path):
        nonlocal sloc
        row, h = alive.pop(path)
        sloc -= row.get("sloc") or 0
        for run, rules in h.items():
            if run not in counts:
                continue
            if rules:
                with_hits[run] -= 1
            for rule_id, n in rules.items():
                counts[run][rule_id] -= n
                if not counts[run][rule_id]:
                    del counts[run][rule_id]

    def add(path, row):
        nonlocal sloc
        h = hits.get((row["commit_sha"], path), {})
        alive[path] = (row, h)
        sloc += row.get("sloc") or 0
        for run, rules in h.items():
            if run not in counts:
                continue
            if rules:
                with_hits[run] += 1
            for rule_id, n in rules.items():
                counts[run][rule_id] += n

    life_idioms = {run: {} for run in runs}
    rows = []
    n_rows = 0
    for c in commits:
        todo = events.get(c["commit_order"])
        if not todo:
            continue
        for kind, path, row in sorted(todo, key=lambda e: e[0]):  # removals first
            if path in alive:
                drop(path)
            if kind:
                add(path, row)

        floor = c.get("python_floor_key")
        out_runs = {}
        for run in runs:
            vec, idioms, forms = _judge(counts[run], meta[run], floor)
            out_runs[run] = {"hits": sum(vec), "files_with_hits": with_hits[run],
                             "status": vec, "idioms": idioms, "forms": forms}
            for idiom, iv in idioms.items():
                rec = life_idioms[run].get(idiom)
                if rec is None:
                    rec = life_idioms[run][idiom] = {
                        "first_sha": c["commit_sha"], "first_date": c["author_date"],
                        "first_by_status": [None] * 4, "peak_hits": 0}
                rec["last_sha"], rec["last_date"] = c["commit_sha"], c["author_date"]
                rec["peak_hits"] = max(rec["peak_hits"], sum(iv))
                for s in range(4):
                    if iv[s] and rec["first_by_status"][s] is None:
                        rec["first_by_status"][s] = c["author_date"]
        row = {
            "full_name": full_name, "commit_sha": c["commit_sha"],
            "commit_order": c["commit_order"], "author_date": c["author_date"],
            "committer_date": c.get("committer_date"), "python_floor": c.get("python_floor"),
            "python_floor_key": floor, "alive_files": len(alive), "alive_sloc": sloc,
            "py_files_total": c.get("py_files_total"), "runs": out_runs,
        }
        n_rows += 1
        if emit:
            emit(row)
        else:
            rows.append(row)

    pin = commits[-1] if commits else {}
    life_runs = {}
    for run in runs:
        vec, idioms, _forms = _judge(counts[run], meta[run], pin.get("python_floor_key"))
        for idiom, rec in life_idioms[run].items():
            rec["at_pin"] = idioms.get(idiom, [0, 0, 0, 0])
        fired = {rule for (_s, _p), h in hits.items() for rule in h.get(run, {})}
        life_runs[run] = {
            "hits_at_pin": vec, "idioms_at_pin": len(idioms),
            "idioms_ever": len(life_idioms[run]), "rules_fired_ever": len(fired),
            "rules": len(meta[run]), "idioms": life_idioms[run],
            "rules_at_pin": {k: v for k, v in counts[run].items() if v > 0},
        }
    life = {
        "full_name": full_name,
        "first_date": commits[0]["author_date"] if commits else None,
        "pin_date": pin.get("author_date"), "pin_sha": pin.get("commit_sha"),
        "commits": len(commits), "commits_changing_py": n_rows,
        "paths_ever": len({f["file_path"] for f in files}),
        "paths_at_pin": len(alive), "removals": len(removals),
        "pin_floor": pin.get("python_floor"), "unordered_rows": unordered,
        "runs": life_runs,
    }
    return rows, life
