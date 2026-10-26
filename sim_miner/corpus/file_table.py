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
import re
import hashlib

from .code_metrics import (
    ast_metrics,
    classify_path,
    future_imports,
    identifier_literal_tokens,
    line_metrics,
)
from .version import fmt as fmt_version, pack_or_none


# Columns that measure idiom USAGE rather than opportunity. Recorded for
# analysis; never permitted to feed a gate or a ranking term, or the study
# would guarantee its own result. Standing rule 3.
def _age_days(first_seen, when) -> int | None:
    """How old the file was at this commit. None if its birth is unknown."""
    if first_seen is None or when is None:
        return None
    return max(0, (when - first_seen).days)


NUMERATOR_COLUMNS = frozenset(
    {
        "annotated_functions",
        "annotated_params",
        "future_imports",
    }
)

FILE_COLUMNS = (
    # identity. full_name is the FOREIGN KEY into repos.jsonl, and it carries
    # the join on its own -- repo_url is a function of it, and repeating it
    # cost 8.5% of the table to say the same thing on every row.
    "full_name",
    "commit_sha",
    "file_path",
    "author_date",
    # size and shape
    "loc",
    "sloc",
    "blank_lines",
    "comment_lines",
    "chars",
    "ast_nodes",
    "functions",
    "classes",
    "parses",
    # complexity -- does complex code resist modernisation?
    "max_nesting",
    "cyclomatic",
    "max_function_length",
    # typing posture. imports_typing_extensions is DENOMINATOR-relevant:
    # a backport lets an idiom appear below the declared floor.
    "imports_typing",
    "imports_typing_extensions",
    "annotated_functions",
    "total_params",
    "annotated_params",
    # documentation and dependency surface
    "docstring_count",
    "has_module_docstring",
    "import_count",
    # where the file sits and what it is
    "path_depth",
    "is_init",
    "is_entrypoint",
    # churn: what THIS commit did to THIS file, and how old it was then.
    # The data was already in the --numstat pass and thrown away.
    "lines_added",
    "lines_deleted",
    "change_kind",
    "file_age_days",
    "commit_ordinal",
    # content, for downstream equivalence judgements
    "content_sha256",
    "identifier_literal_tokens",
    # eligibility inputs
    "python_floor_at_commit",
    "python_floor_key",
    "future_imports",
    # exclusions
    "is_test",
    "is_vendored",
    "is_generated",
)


def build_file_row(
    *,
    full_name: str,
    commit_sha: str,
    author_date: dt.datetime,
    file_path: str,
    content: str,
    floor_at_commit: tuple[int, int] | None,
    first_seen: dt.datetime | None = None,
    ordinal: int = 0,
    churn: dict | None = None,
) -> dict:
    lm = line_metrics(content)
    am = ast_metrics(content)
    kind = classify_path(file_path)
    rel = file_path.replace("\\", "/").lstrip("/")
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
        "max_nesting": am.max_nesting,
        "cyclomatic": am.cyclomatic,
        "max_function_length": am.max_function_length,
        "imports_typing": am.imports_typing,
        "imports_typing_extensions": am.imports_typing_extensions,
        "annotated_functions": am.annotated_functions,
        "total_params": am.total_params,
        "annotated_params": am.annotated_params,
        "docstring_count": am.docstring_count,
        "has_module_docstring": am.has_module_docstring,
        "import_count": am.import_count,
        "path_depth": rel.count("/"),
        "is_init": rel.rsplit("/", 1)[-1] == "__init__.py",
        "is_entrypoint": "__name__" in content and "__main__" in content,
        "lines_added": (churn or {}).get("lines_added", 0),
        "lines_deleted": (churn or {}).get("lines_deleted", 0),
        "change_kind": (churn or {}).get("change_kind"),
        "file_age_days": _age_days(first_seen, author_date),
        "commit_ordinal": ordinal,
        "functions": am.functions,
        "classes": am.classes,
        "parses": am.parses,
        "content_sha256": hashlib.sha256(
            content.encode("utf-8", "replace")
        ).hexdigest(),
        "identifier_literal_tokens": identifier_literal_tokens(content),
        # Two columns for one fact, deliberately. The string is what a person
        # reads; the key is what anything COMPARES, because "3.10" < "3.5" is
        # true as a string and false as a version. See miner/version.py.
        "python_floor_at_commit": (
            fmt_version(floor_at_commit) if floor_at_commit else None
        ),
        "python_floor_key": pack_or_none(floor_at_commit),
        "future_imports": future_imports(content),
        "is_test": kind.is_test,
        "is_vendored": kind.is_vendored,
        "is_generated": kind.is_generated,
    }


_RAW_LINE = re.compile(r"^:[0-7]{6} [0-7]{6} [0-9a-f]+ [0-9a-f]+ ([A-Z])\d*\t(.*)$")


def parse_commit_chain(git_log: str) -> dict[str, list[tuple]]:
    """Every commit touching every file, newest first, WITH its churn.

    Parsed from one `git log --raw --numstat` walk, so it costs one
    subprocess per repository rather than one per file. Each entry is
    (commit_sha, author_datetime, churn), where churn carries what this
    commit did to THIS file -- lines added and deleted, and whether the
    file was added, modified, deleted or renamed.

    The churn was always in the output and was being discarded. Without it
    per file, the corpus cannot answer whether actively-edited files adopt
    idioms sooner, which is the most interesting question its design
    supports.
    """
    out: dict[str, list[tuple]] = {}
    sha: str | None = None
    when: dt.datetime | None = None
    pending: dict[str, dict] = {}

    def flush():
        for path, churn in pending.items():
            out.setdefault(path, []).append((sha, when, churn))
        pending.clear()

    for line in git_log.splitlines():
        if line.startswith("@@@"):
            flush()
            head_, _, iso = line[3:].partition("	")
            sha = head_
            try:
                # The FULL timestamp. Truncating to the day made every
                # commit sharing a date with a manifest edit take the new
                # interpreter floor, including ones written hours before.
                when = dt.datetime.fromisoformat(iso.strip())
            except ValueError:
                sha, when = None, None
            continue
        if sha is None:
            continue

        m = _RAW_LINE.match(line)
        if m:
            kind, paths = m.group(1), m.group(2).split("	")
            path = paths[-1]  # for a rename, the NEW name
            pending.setdefault(path, {"lines_added": 0, "lines_deleted": 0})
            pending[path]["change_kind"] = kind
            if kind == "R" and len(paths) == 2:
                # Keyed by the new name, so the old one would otherwise never
                # record that it stopped existing. See removals().
                pending[path]["renamed_from"] = paths[0]
            continue

        parts = line.split("	")
        if len(parts) == 1 and parts[0].strip():
            # `--name-only` output: a bare path, no churn available. Kept
            # so a log captured either way still parses.
            pending.setdefault(
                parts[0].strip(),
                {"lines_added": 0, "lines_deleted": 0, "change_kind": None},
            )
            continue
        if len(parts) >= 3:
            add_s, del_s, path = parts[0], parts[1], _numstat_path(parts[-1])
            if not path:
                continue
            e = pending.setdefault(path, {"lines_added": 0, "lines_deleted": 0})
            e.setdefault("change_kind", None)
            # git writes "-	-" for a binary file: no line counts exist.
            if add_s != "-" and del_s != "-":
                try:
                    e["lines_added"] += int(add_s)
                    e["lines_deleted"] += int(del_s)
                except ValueError:
                    pass
    flush()
    return out


def parse_last_touch(git_log: str) -> dict[str, tuple[str, dt.date]]:
    """Head of each chain - the commit that last touched each file."""
    return {p: entries[0] for p, entries in parse_commit_chain(git_log).items()}


def removals(full_name: str, chain: dict[str, list[tuple]]) -> list[dict]:
    """When each .py path stopped existing: deleted, or renamed to another.

    The file table has a row each time a file's content changed, which says
    when a path appeared and what it held, but never when it went away.
    Rebuilding a repository as it stood at a past commit needs both, or a
    deleted or renamed-away file stays alive in every later snapshot. One row
    per event, oldest first.
    """
    out: list[dict] = []
    for path, entries in chain.items():
        for sha, when, churn in entries:
            event = None
            if churn.get("change_kind") == "D" and path.endswith(".py"):
                event = (path, "deleted", None)
            old = churn.get("renamed_from")
            if old and old.endswith(".py"):
                out.append(_removal(full_name, sha, when, old, "renamed", path))
            if event:
                out.append(_removal(full_name, sha, when, *event))
    return sorted(out, key=lambda r: (r["author_date"], r["file_path"]))


def _removal(full_name, sha, when, path, how, renamed_to) -> dict:
    return {
        "full_name": full_name,
        "commit_sha": sha,
        "author_date": when.isoformat() if hasattr(when, "isoformat") else when,
        "file_path": path,
        "how": how,
        "renamed_to": renamed_to,
    }


_RENAME_BRACE = re.compile(r"\{([^{}]*) => ([^{}]*)\}")


def _numstat_path(p: str) -> str:
    """The new path, from numstat's rename notation, or the path unchanged.

    With -M, `--numstat` writes a rename as "old => new", or with the common
    part factored out as "dir/{a => b}/f.py". Read literally, each was a path
    of its own: 80 phantom paths on JohnHammond/katana, and the renamed file
    lost its churn to them.
    """
    if " => " not in p:
        return p
    if "{" in p:
        p = _RENAME_BRACE.sub(lambda m: m.group(2), p)
        return re.sub(r"/{2,}", "/", p).strip("/")
    return p.split(" => ", 1)[1]
