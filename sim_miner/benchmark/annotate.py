"""Annotate each detected code block with what else is true about it.

Layer 3 does NOT re-grain. One instance in, one annotated instance out.
Layer 2 says "this idiom occurs at these lines"; layer 3 says "and here is
the block it replaced".

It adds THREE columns and no more:

    cut            paired | unpaired
    pair_source    how the counterpart was established
    non_idiomatic  a REFERENCE to the counterpart: commit, path, lines

Everything else about an occurrence is a join away, and the first draft
proved why that matters. It copied the commit's author, date and subject
onto every row and quoted the matched source: 1.46M rows came to 1,433 MB,
of which only 29% was source text -- the rest was layer 1's own columns
restated 1.46 million times. Copies also drift: a row claiming a date its
own commit row contradicts is a bug with no owner.

    (full_name, commit_sha, file_path) -> files.jsonl
    (full_name, commit_sha)            -> repo_commits.jsonl

PAIRING. A modern block pairs with the nearest EARLIER legacy block of the
same idiom in the same file -- `pair_source: migration_commit`, evidence
someone performed the migration. Ordering comes from the commit table, not
from the order instances happen to arrive in. A later legacy occurrence is
not a counterpart; two styles coexisting is not a migration.

Pure: two lists of dicts in, one out. No git, no ast-grep, no content
read -- which is what lets it be tested on a dozen hand-written rows.
"""
from __future__ import annotations

from collections import defaultdict

SCHEMA_VERSION = 1

MODERN, LEGACY = "modern", "legacy"

# Exactly what layer 3 contributes. Anything else belongs to a join.
ANNOTATION_COLUMNS = ("cut", "pair_source", "non_idiomatic")


def _order_key(inst: dict, commits: dict):
    """Where this instance sits in history, or None if we cannot tell.

    None means unknown, and an unknown position must never be ordered
    against a known one: pairing on a guess would invent migrations.
    """
    c = commits.get(inst.get("commit_sha"))
    if not c:
        return None
    ts = c.get("author_timestamp")
    return (ts, c.get("commit_order", 0)) if ts is not None else None


def annotate(instances: list[dict], commit_rows: list[dict]) -> list[dict]:
    commits = {c["commit_sha"]: c for c in commit_rows}

    legacy_by_slot: dict[tuple, list[tuple]] = defaultdict(list)
    for i in instances:
        if i.get("side") != LEGACY:
            continue
        key = _order_key(i, commits)
        if key is None:
            continue                  # unplaceable in history; cannot pair
        slot = (i["full_name"], i["file_path"], i["idiom_id"])
        legacy_by_slot[slot].append((key, i))
    for v in legacy_by_slot.values():
        v.sort(key=lambda kv: kv[0])

    out: list[dict] = []
    for i in instances:
        counterpart = None
        here = _order_key(i, commits)
        if i.get("side") == MODERN and here is not None:
            slot = (i["full_name"], i["file_path"], i["idiom_id"])
            earlier = [inst for key, inst in legacy_by_slot.get(slot, ())
                       if key < here]
            if earlier:
                counterpart = earlier[-1]        # the nearest one before

        row = dict(i)
        row["cut"] = "paired" if counterpart else "unpaired"
        row["pair_source"] = "migration_commit" if counterpart else None
        row["non_idiomatic"] = {
            "commit_sha": counterpart["commit_sha"],
            "file_path": counterpart["file_path"],
            "line_start": counterpart["line_start"],
            "line_end": counterpart["line_end"],
        } if counterpart else None
        out.append(row)
    return out
