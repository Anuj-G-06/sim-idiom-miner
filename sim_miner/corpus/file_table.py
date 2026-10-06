"""`files.jsonl` — one row per (file, commit). The grain layer 1 hands on.

A file appears once per commit that touched it. That is the finest granularity
git offers without reading historical blobs, and it is what lets a first use be
dated and compared against its PEP's release. It also breaks anything that
assumes one row per file: aggregate DISTINCT FILES, never rows.

Detection enriches each row into code-block rows (line spans, idiom, form), so
nothing here may depend on whether an idiom is present. These columns describe
the *opportunity surface*: how much code there is, whether it parses, whether
it is the project's own, and what the interpreter would have allowed.

Why each group is here:

  identity      the join key detection writes back against. full_name is the
                foreign key into repos.jsonl, which holds everything that is
                constant per repository.
  size/shape    "412 uses" means nothing unnormalised; rates are per 1,000 SLOC
  content       hash and token count -- emitted for the matching layer, which
                decides equivalence; layer 1 does not
  eligibility   floor at the commit, plus __future__ imports, which decide what
                the file COULD have used. The floor ships twice: a readable
                string and `python_floor_key`, an order-preserving integer.
                Sort and compare on the KEY -- "3.10" < "3.5" as a string.
  exclusions    test / vendored / generated, recorded rather than silently dropped
"""
from __future__ import annotations

import datetime as dt
import hashlib

from .code_metrics import (ast_metrics, classify_path, future_imports,
                    identifier_literal_tokens, line_metrics)
from .version import fmt as fmt_version, pack_or_none

FILE_COLUMNS = (
    # identity. full_name is the FOREIGN KEY into repos.jsonl, and it carries
    # the join on its own -- repo_url is a function of it, and repeating it
    # cost 8.5% of the table to say the same thing on every row.
    "full_name", "commit_sha", "file_path", "author_date",
    # size and shape
    "loc", "sloc", "blank_lines", "comment_lines", "chars",
    "ast_nodes", "functions", "classes", "parses",
    # content, for downstream equivalence judgements
    "content_sha256", "identifier_literal_tokens",
    # eligibility inputs
    "python_floor_at_commit", "python_floor_key", "future_imports",
    # exclusions
    "is_test", "is_vendored", "is_generated",
)


def build_file_row(*, full_name: str, commit_sha: str,
                   author_date: dt.date, file_path: str, content: str,
                   floor_at_commit: tuple[int, int] | None) -> dict:
    lm = line_metrics(content)
    am = ast_metrics(content)
    kind = classify_path(file_path)
    return {
        "full_name": full_name,
        "commit_sha": commit_sha,
        "file_path": file_path.replace("\\", "/").lstrip("/"),
        "author_date": author_date.isoformat(),

        "loc": lm.loc,
        "sloc": lm.sloc,
        "blank_lines": lm.blank_lines,
        "comment_lines": lm.comment_lines,
        "chars": lm.chars,
        "ast_nodes": am.nodes,
        "functions": am.functions,
        "classes": am.classes,
        "parses": am.parses,

        "content_sha256": hashlib.sha256(content.encode("utf-8", "replace")).hexdigest(),
        "identifier_literal_tokens": identifier_literal_tokens(content),

        # Two columns for one fact, deliberately. The string is what a person
        # reads; the key is what anything COMPARES, because "3.10" < "3.5" is
        # true as a string and false as a version. See miner/version.py.
        "python_floor_at_commit": (fmt_version(floor_at_commit)
                                   if floor_at_commit else None),
        "python_floor_key": pack_or_none(floor_at_commit),
        "future_imports": future_imports(content),

        "is_test": kind.is_test,
        "is_vendored": kind.is_vendored,
        "is_generated": kind.is_generated,
    }


def parse_commit_chain(git_log: str) -> dict[str, list[tuple[str, dt.date]]]:
    """Every commit that touched each file, newest first.

    The chain IS the timeseries, and it is the finest granularity git offers
    without reading blobs. Keeping only the newest touch answers "what is this
    file now"; keeping the chain answers "when did this change, and what was
    the interpreter floor at that moment" - which is the only way to date a
    first use, or to spot one that predates the release.

    Parsed from a single `git log --format=@@@%H%x09%aI --name-only` walk, so
    it costs one subprocess per repository rather than one per file.
    """
    out: dict[str, list[tuple[str, dt.datetime]]] = {}
    sha: str | None = None
    when: dt.datetime | None = None
    for line in git_log.splitlines():
        if line.startswith("@@@"):
            sha, _, iso = line[3:].partition("	")
            try:
                # The FULL timestamp, not iso[:10]. The floor is resolved
                # from this, and truncating to the day made every commit
                # sharing a date with a manifest edit take the new floor --
                # including ones made hours before it.
                when = dt.datetime.fromisoformat(iso.strip())
            except ValueError:
                sha, when = None, None
            continue
        path = line.strip()
        if path and sha and when:
            out.setdefault(path, []).append((sha, when))
    return out


def parse_last_touch(git_log: str) -> dict[str, tuple[str, dt.date]]:
    """Head of each chain - the commit that last touched each file."""
    return {p: entries[0] for p, entries in parse_commit_chain(git_log).items()}
