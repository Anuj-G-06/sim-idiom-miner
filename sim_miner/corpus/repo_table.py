"""`repos.jsonl` — one row per repository.

Layer 1 emits two tables joined on `full_name`:

    repos.jsonl   one row per repo             key: full_name
    files.jsonl   one row per (file, commit)   key: (full_name, file_path, commit_sha)

Why the split, beyond tidiness. Three things the pipeline already computed
had nowhere to live and were being discarded:

  - the FLOOR CHAIN. build_files reconstructs the whole step function in order
    to resolve each commit's floor, then throws it away. The chain is the
    gate-lag signal -- when a project raised its floor, and how long after the
    release -- and it cannot be rebuilt from the per-commit column, because
    that column only reports the floor on days a file happened to change.
  - floor SOURCE and CONFIDENCE. FloorPeriod has carried both all along and
    nothing ever wrote them out, so a floor inferred from trove classifiers
    was indistinguishable from one the project declared.
  - the measured profile of every GATED repo. corpus.jsonl holds only what
    survived the cut, so the rest were cloned, measured, and forgotten.

What deliberately does NOT move here: the per-file measurements stay at
(file, commit) grain even though 19 of their 22 columns are currently
constant across a file's commits. That constancy is an artefact of reading
content at HEAD, which is a recorded limitation, not a property of the
domain. Read historical blobs and loc, sloc, ast_nodes and content_sha256 all
start varying per commit. Normalising it away would bake the limitation into
the schema and have to be undone.
"""

from __future__ import annotations

from .floor import FloorPeriod
from .version import fmt as fmt_version, pack_or_none

REPO_COLUMNS = (
    # identity — full_name is the foreign key files.jsonl joins on
    "full_name",
    "repo_url",
    "default_branch",
    "commit_sha",
    "snapshot_date",
    # what the API knew, at stage 2
    "stars",
    "forks",
    "license",
    "first_commit_date",
    "last_commit_date",
    "files_per_project",
    "committers_per_project",
    "funnel_stage_admitted",
    # what the clone measured, at stage 4
    "files",
    "commit_rows",
    "sloc_total",
    "sloc_original",
    "comment_lines",
    "ast_nodes",
    "comment_ratio",
    "ast_per_sloc",
    "parse_failures",
    "parse_failure_rate",
    "test_files",
    "excluded_files",
    # the interpreter floor, as a step function rather than a scalar
    "floor_chain",
    "floor_first",
    "floor_first_key",
    "floor_last",
    "floor_last_key",
    "n_floor_changes",
    "eligibility_testable",
    # the window actually walked
    "first_commit_observed",
    "last_commit_observed",
    # the history, in aggregate, from repo_commits
    "commits_total",
    "commits_measured",
    "merges",
    "py_lines_added_lifetime",
    "py_lines_deleted_lifetime",
    "py_files_added_lifetime",
    "py_files_deleted_lifetime",
    # Accumulating the churn gives the .py count at every commit -- but git
    # shows no diff for a merge, so a file added or deleted ONLY inside one
    # is never counted. Both numbers are published and the gap with them,
    # so the trajectory can be trusted exactly where the gap is zero.
    "py_files_at_head",
    "py_files_cumulative",
    "py_files_drift",
    # criterion B6 (docs/09): commits that reached the main line through a
    # merge, and when the repository first added an agent config file. Set
    # by measure after this row is built, None until then.
    "merged_commits",
    "ai_config_first_added_sha",
    "ai_config_first_added_date",
    "ai_config_first_added_path",
)

_FROM_CANDIDATE = (
    "full_name",
    "repo_url",
    "default_branch",
    "snapshot_date",
    "stars",
    "forks",
    "license",
    "first_commit_date",
    "last_commit_date",
    "files_per_project",
    "committers_per_project",
    "funnel_stage_admitted",
)

_FROM_PROFILE = (
    "files",
    "commit_rows",
    "sloc_total",
    "sloc_original",
    "comment_lines",
    "ast_nodes",
    "comment_ratio",
    "ast_per_sloc",
    "parse_failures",
    "parse_failure_rate",
    "test_files",
    "excluded_files",
)


def floor_chain(timeline: list[FloorPeriod]) -> list[dict]:
    """The step function, serialised: one entry per period that has a floor.

    Each entry carries both forms of the version for the same reason the file
    table does -- the string is what a person reads, the key is what anything
    compares, because "3.10" < "3.6" is true as a string.
    """
    out = []
    for p in timeline:
        if p.floor is None:
            continue
        out.append(
            {
                "from": p.effective_from.isoformat(),
                "to": p.effective_to.isoformat() if p.effective_to else None,
                "version": fmt_version(p.floor),
                "key": pack_or_none(p.floor),
                "source": p.source_file,
                "confidence": p.confidence,
            }
        )
    return out


def history_summary(commit_rows: list[dict], py_files_at_head: int) -> dict:
    """Lifetime churn, and how far the accumulated file count drifted.

    The drift is always >= 0 in practice: a merge that deletes a file hides
    the deletion, so the running total over-counts. Zero means every add and
    delete in this repo's history was visible on a non-merge commit, and the
    whole py_files_total curve can be read literally.
    """
    cum = commit_rows[-1]["py_files_total"] if commit_rows else 0
    return {
        "commits_total": len(commit_rows),
        "commits_measured": sum(1 for c in commit_rows if c.get("measured")),
        "merges": sum(1 for c in commit_rows if c.get("is_merge")),
        "py_lines_added_lifetime": sum(c["py_lines_added"] for c in commit_rows),
        "py_lines_deleted_lifetime": sum(c["py_lines_deleted"] for c in commit_rows),
        "py_files_added_lifetime": sum(c["py_files_added"] for c in commit_rows),
        "py_files_deleted_lifetime": sum(c["py_files_deleted"] for c in commit_rows),
        "py_files_at_head": py_files_at_head,
        "py_files_cumulative": cum,
        "py_files_drift": cum - py_files_at_head,
    }


def build_repo_row(
    *,
    candidate: dict,
    profile: dict,
    timeline: list[FloorPeriod],
    pinned_sha: str,
    observed: tuple[str | None, str | None],
    history: dict,
) -> dict:
    chain = floor_chain(timeline)
    first = chain[0] if chain else None
    # The floor at the pin, so only an entry still in effect. A floor ends when
    # its source is deleted or stops declaring one, and the chain skips the
    # floorless period after it, so its last entry can be a floor that ended.
    last = chain[-1] if chain and chain[-1]["to"] is None else None

    row = {k: candidate.get(k) for k in _FROM_CANDIDATE}
    row.update({k: profile.get(k) for k in _FROM_PROFILE})
    row.update(
        {
            "commit_sha": pinned_sha,
            "floor_chain": chain,
            "floor_first": first["version"] if first else None,
            "floor_first_key": first["key"] if first else None,
            "floor_last": last["version"] if last else None,
            "floor_last_key": last["key"] if last else None,
            "n_floor_changes": len(chain),
            # Without a declared floor, stage 7 cannot say whether an idiom COULD
            # have been used, so the repo contributes files but no denominator.
            # Stated as a column so the shortfall is counted rather than inferred.
            "eligibility_testable": bool(chain),
            "first_commit_observed": observed[0],
            "last_commit_observed": observed[1],
        }
    )
    row.update(history)
    return {k: row.get(k) for k in REPO_COLUMNS}
