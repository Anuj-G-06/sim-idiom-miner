"""Stages 3-4: acquire the gated survivors, then measure them.

    python -m miner.build_files --corpus candidates.jsonl

Emits THREE tables. Everything here is time-dependent -- that is the main
ingredient of an evolving benchmark -- so there is a grain at which a moment
can be addressed directly, at the repository level as well as the file level:

    repos.jsonl         one row per repo            what does not change
    repo_commits.jsonl  one row per (repo, commit)  the repo's state, over time
    files.jsonl         one row per (file, commit)  the file's state, over time

Joined on `full_name`, and on `(full_name, commit_sha)` for a moment.

File content is read AT each row's own commit, not at HEAD. That costs a
one-off blob backfill per repo (~3 s, ~20 MB) and one `cat-file --batch`
process; see miner/blobs.py for why both are needed.

Reads candidates.jsonl (stage 2), clones each repo at its default branch, pins
the SHA, reconstructs the interpreter-floor step function from the packaging
files' own history, and writes ONE ROW PER (FILE, COMMIT).

It reads candidates, not corpus: the cut happens at stage 6, after these
columns exist. corpus.jsonl is this pipeline's OUTPUT, not its input.

Blobless clones (`--filter=blob:none`): full history metadata, blobs fetched on
demand. The alternative, a shallow clone, cannot answer historical questions at
all, and a full clone of fifty repos is tens of gigabytes.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath

# The repo-wide data tree; see sim_miner/paths.py.
_D = Path(__file__).resolve().parents[2] / "data"

from .agent_config import config_entries, first_agent_config
from .content import backfill, read_many
from .ci_config import CI_PATHS, ci_python_versions
from .commit_table import LOG_ARGS, build_commit_rows, parse_commit_log
from .file_table import build_file_row, parse_commit_chain, removals
from .floor import FloorChange, build_timeline, floor_at
from .merged_commits import collect as collect_merged
from .rank import repo_profiles
from .repo_table import build_repo_row, history_summary

MANIFESTS = ("pyproject.toml", "setup.py", "setup.cfg")
# Python spells the same requirement two ways, and a parser that knows only
# one reports "no floor declared" for every project using the other:
#
#   pyproject.toml   requires-python = ">=3.10"     PEP 621
#   setup.py         python_requires=">=3.10"       setuptools
#   setup.cfg        python_requires = >=3.10       setuptools, unquoted
#
# Matching only `requires-python` is what left 9 of 20 repos floorless in the
# 5 Oct 2026 audit. The value may be unquoted (setup.cfg), so the alternation
# ends at a quote, comma or newline -- never mid-specifier, because the whole
# set expression is needed: ">=2.7, !=3.0.*, ... !=3.5.*" resolves to 3.6 and
# truncating it would report 2.7.
_REQ = re.compile(
    r"""^[^\S
]*                            # start of line, no comment before it
        (?:requires-python|python_requires)   # both spellings
        \s*=\s*
        (?:\(\s*)?                             # setup.py may wrap it in brackets, across lines
        (?:  "([^"]+)"                         # double quoted
          | '([^']+)'                          # single quoted
          | ([^
,#(]+?)                       # bare, as setup.cfg writes it
        )\s*\)?\s*(?:,|\#|$)
    """,
    re.I | re.M | re.X,
)
_CLS = re.compile(r"Programming Language :: Python :: (\d+\.\d+)")


_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")


def _poetry_python(text: str) -> str | None:
    """Poetry's `python = "..."` under [tool.poetry.dependencies], or None.

    The section runs to the next table header, not to the next "[", because
    dependency entries hold lists.
    """
    start = re.search(r"^\[tool\.poetry\.dependencies\][ \t]*$", text, re.M)
    if not start:
        return None
    rest = text[start.end():]
    end = re.search(r"^\[", rest, re.M)
    m = re.search(r"""^[ \t]*python[ \t]*=[ \t]*["']([^"']+)["']""", rest[:end.start()] if end else rest, re.M)
    return m.group(1).strip() if m else None


def declared_requires_python(text: str) -> str | None:
    """The declared requires-python specifier, in any spelling, or None.

    Returns the WHOLE specifier. Resolving it to a floor is floor.py's job,
    because it is a set expression and not a bound. `python_requires=NAME`
    resolves when NAME is a literal constant in the same file, and is
    undeclared otherwise. Poetry's `python` dependency counts when no
    requires-python is present (#34).
    """
    text = text or ""
    m = _REQ.search(text)
    if not m:
        return _poetry_python(text)
    value = next(g for g in m.groups() if g is not None).strip()
    if _IDENTIFIER.match(value):
        const = re.search(r"""^[ \t]*%s[ \t]*=[ \t]*["']([^"']+)["']""" % re.escape(value), text, re.M)
        return const.group(1).strip() if const else None
    return value


# Seconds one git call may take, unless the call names its own; `--timeout`
# sets it. Thirty minutes covered 1,998 of the corpus's 2,000 repositories.
# In the other two, `log --numstat -M` over the whole history ran longer:
# bitwire-it/ipblocklist rewrites lists of millions of lines in its commits,
# and Jman-Github/Patch-Bundle-Registry has commits of thousands of files for
# rename detection to pair up. Both were measured alone with a longer limit.
GIT_TIMEOUT = 1800


def git(cwd: Path | None, *args: str, timeout: int | None = None) -> str:
    # Paths as UTF-8, not quoted: git quotes a non-ASCII path ("caf\303\251.py"),
    # so it ended in `.py"` and was skipped as not Python (#40). 22 corpus
    # repositories have such a path in their main line, and at the pins they
    # hold 2,250 .py files that were lost that way.
    cmd = ["git", "-c", "core.quotePath=false"] + (["-C", str(cwd)] if cwd else []) + list(args)
    p = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=timeout or GIT_TIMEOUT,
        encoding="utf-8",
        errors="replace",
    )
    if p.returncode != 0:
        raise RuntimeError((p.stderr or "")[:200])
    return p.stdout


def clone(full_name: str, dest: Path, pin: str | None = None) -> str:
    """Blobless, working-tree-less clone (or reuse), returning the pinned SHA.

    With `pin`, HEAD is detached at that commit, so every HEAD-relative read
    that follows (ls-tree, the log walks, the floor history) measures the
    snapshot the manifest pinned. Without it a reused clone is as old as the
    run that made it and a fresh one as new as today, and one corpus mixes
    snapshots from different weeks.

    `--no-checkout` because nothing here reads the working tree: file lists
    come from `git ls-files` (the index) and every byte of content comes
    from `git cat-file` (the object store). Checking out is pure cost, and
    on Windows it is also a failure: fportantier/habu carries a file named
    `pull_request_template.md.` and NTFS cannot create a trailing-dot name,
    so the clone aborted and the whole repository was lost from the corpus.
    Not checking out sidesteps every filesystem-specific path restriction --
    reserved names, case collisions, path length -- for all of them at once.
    """
    if not (dest / ".git").exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        git(
            None,
            "clone",
            "--quiet",
            "--no-checkout",
            "--filter=blob:none",
            "https://github.com/%s.git" % full_name,
            str(dest),
        )
        # core.bare, because --no-checkout alone leaves a repository that
        # LOOKS catastrophically broken: HEAD points at content, the work
        # tree is empty, so `git status` reports every tracked file as
        # deleted. An editor that scans the cache folder sums that across
        # every clone -- 28,592 phantom deletions across 64 repositories.
        # Marking them bare makes status refuse outright, and every command
        # this pipeline uses (ls-tree, cat-file, log, show, rev-parse) reads
        # the object store and works unchanged.
        git(dest, "config", "core.bare", "true")
    if pin:
        try:
            git(dest, "cat-file", "-e", pin + "^{commit}")
        except RuntimeError:
            # No --filter: a partial clone applies its stored filter, and a
            # backfilled (full) clone must not be turned partial again.
            git(dest, "fetch", "--quiet", "origin", pin)
        git(dest, "update-ref", "--no-deref", "HEAD", pin)
    return git(dest, "rev-parse", "HEAD").strip()


def floor_state_at(text: str, when: dt.date, manifest: str) -> FloorChange | None:
    """What one manifest declared, read from its WHOLE contents at a commit.

    The whole contents, not a diff hunk. Trove classifiers are a SET spread
    over many lines, so a commit that re-sorts the block or adds one entry
    shows only the lines it touched -- and the minimum of a partial set is a
    floor that is too low. That read made four of twenty repositories appear
    to LOWER their floor over time, django-baton from 3.11 to 3.5 in 2025.
    """
    req = declared_requires_python(text)
    cls = _CLS.findall(text)
    if not (req or cls):
        return None
    return FloorChange(when, manifest, req, cls)


def main_line_times(repo: Path) -> dict[str, dt.datetime]:
    """When each first-parent commit landed: its committer date, in first-parent order.

    The floor is read along the main line in commit order (criterion B4,
    #34). Committer dates nearly always rise along it; one that runs
    backwards is moved a microsecond past the commit before, so time order is
    exactly first-parent order and a lookup by this time finds its commit.
    """
    out: dict[str, dt.datetime] = {}
    last = None
    for line in git(repo, "log", "--first-parent", "--reverse", "--format=%H %cI").splitlines():
        sha, _, date_s = line.partition(" ")
        when = dt.datetime.fromisoformat(date_s.strip())
        if last is not None and when <= last:
            when = last + dt.timedelta(microseconds=1)
        out[sha] = last = when
    return out


def floor_history(repo: Path) -> list[FloorChange]:
    """The floor's sources as each first-parent commit's own files declare them.

    Criterion B4 (#34): every source, the root manifests and every CI file
    the repository has tracked, is read in each first-parent commit whose
    change touches one of them, and a change is recorded wherever a source
    reads differently from the commit before. A source absent from a commit,
    or declaring nothing in it, is recorded as declaring nothing, so its old
    floor stops counting. Changes are timed by main_line_times, when they
    landed. Each read is the whole file, not the lines a commit edited, since
    classifiers are a set spread over many lines.

    Run 1 walked every branch by author date and only ever added readings,
    so side-branch edits counted before they landed, commits that landed late
    took the floor from their author date, and a deleted CI file kept its
    floor for good: 23% of first-parent commits carried a floor their own
    files did not declare.
    """
    times = main_line_times(repo)
    sources = list(MANIFESTS) + [p for p in ci_tracked_paths(repo) if p not in MANIFESTS]
    try:
        touching = git(repo, "log", "--first-parent", "--reverse", "--format=%H",
                       "--", *sources).split()
    except RuntimeError:
        return []
    if not touching:
        return []
    texts = read_many(repo, [(c, p) for c in touching for p in sources])
    changes: list[FloorChange] = []
    last: dict[str, tuple] = {}
    for sha in touching:
        when = times.get(sha)
        if when is None:
            continue
        for path in sources:
            change = _source_reading(path, texts.get((sha, path)), when)
            key = (change.requires_python, tuple(change.classifiers))
            if last.get(path, (None, ())) != key:
                changes.append(change)
                last[path] = key
    return changes


def _source_reading(path: str, text: str | None, when) -> FloorChange:
    """What one source declares in one commit's files: declaring nothing when absent or silent.

    A CI test matrix saying "we run on 3.9 through 3.12" is a support-policy
    DECLARATION, the same category of claim as a trove classifier, so it
    stays on the denominator side of standing rule 3. Inferring the floor
    from source instead, spotting syntax that needs a version, would read the
    numerator and make the study circular.
    """
    if text is not None:
        if path in MANIFESTS:
            state = floor_state_at(text, when, path)
            if state is not None:
                return state
        else:
            kind = PurePosixPath(path).name
            versions = ci_python_versions(text, travis=(kind == ".travis.yml"), tox=(kind == "tox.ini"))
            if versions:
                # Passed as the classifier list, which effective_floor reduces to its minimum.
                return FloorChange(when, path, None, ["%d.%d" % v for v in versions])
    return FloorChange(when, path, None, [])


def ci_tracked_paths(repo: Path) -> list[str]:
    """CI config files this repo has ever tracked, as git paths.

    PurePosixPath, not Path: these are paths INSIDE git, which uses forward
    slashes on every platform. Building them with the OS separator would
    produce `.github\\workflows` on Windows and match nothing.
    """
    out: list[str] = []
    for spec in CI_PATHS:
        pattern = (
            (str(PurePosixPath(spec) / "*.yml"), str(PurePosixPath(spec) / "*.yaml"))
            if "/" in spec and not spec.endswith((".yml", ".yaml", ".ini", ".py"))
            else (spec,)
        )
        for pat in pattern:
            try:
                out.extend(
                    git(
                        repo,
                        "log",
                        "--all",
                        "--pretty=format:",
                        "--name-only",
                        "--diff-filter=A",
                        "--",
                        pat,
                    ).split()
                )
            except RuntimeError:
                continue
    return sorted({p for p in out if p})



# ls-tree, not ls-files. `git ls-files` reads the INDEX, and a --no-checkout
# clone has an empty one -- so four repositories cloned cleanly and produced
# zero file rows, which looked exactly like a repository containing no
# Python rather than like a bug. `ls-tree -r HEAD` reads the commit's tree
# and needs no index or working tree at all.
PY_FILES_ARGS = ("ls-tree", "-r", "--name-only", "HEAD")


def py_files(repo: Path) -> list[str]:
    return [p for p in git(repo, *PY_FILES_ARGS).splitlines() if p.endswith(".py")]


# Mainline only, with each merge showing everything it merged. The same
# combination the repo timeseries uses, and for the same reason -- but here
# getting it wrong cost coverage rather than counts.
#
# This walk was `--first-parent --no-merges`, excluding merges on the theory
# that a merge touches paths it did not change. In a pull-request workflow
# that theory deletes the project: every change lands VIA a merge, so a file
# whose whole history is on branches has no qualifying commit at all.
# Measured on havakv/pycox: 26 of 53 files had any row, and the file table
# stopped in 2021 while the repository ran to 2024 -- the point where the
# project moved to PRs. With merges carrying their first-parent diff:
# 53 of 53.
CHAIN_ARGS = ("--first-parent", "--diff-merges=first-parent")


def commit_chain(repo: Path) -> dict[str, list]:
    """Every commit touching every file, newest first — one subprocess."""
    # --raw --numstat, not --name-only: the churn per file was already in
    # reach and was being discarded. -M so a moved file is one rename
    # rather than a delete plus an add.
    log = git(
        repo, "log", *CHAIN_ARGS, "--raw", "--numstat", "-M", "--format=@@@%H%x09%aI"
    )
    return parse_commit_chain(log)


# File versions read and turned into rows at a time. One read for the whole
# repository held every version of every file in memory at once: 2.2 GB for
# a single repository in run 1, with zulip/zulip's 72,110 commits to come.
READ_BATCH = 5000


def batches(paths: list[str], chain: dict[str, list], size: int):
    """`paths` in order, grouped so a group holds about `size` versions.

    A path is never split across groups, so one larger than `size` is a group
    of its own.
    """
    group, n = [], 0
    for rel in paths:
        group.append(rel)
        n += len(chain[rel])
        if n >= size:
            yield group
            group, n = [], 0
    if group:
        yield group


def already_measured(path: Path) -> set[str]:
    """Repositories already written to an output file, for --resume.

    A truncated final line is ignored rather than raised on: a run killed
    mid-write is exactly the case resume exists for, so refusing to parse
    its leftovers would make the crash break the recovery too.
    """
    if not Path(path).exists():
        return set()
    done: set[str] = set()
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            done.add(json.loads(line)["full_name"])
        except (ValueError, KeyError):
            continue                      # partial last line
    return done


def purge_incomplete(paths, done: set[str]) -> dict[str, int]:
    """Before a resume appends, drop what an interrupted run left half-written.

    A repo's rows reach the three tables at different moments, so a kill can
    leave file and commit rows for a repo whose repo row never landed. On
    22 Oct 2026 files.jsonl held 21 repos and repos.jsonl 17. Those repos are
    measured again, so their stale rows go, and so does a truncated last line,
    which the next append would otherwise glue onto a whole row. Streamed,
    because files.jsonl runs to hundreds of megabytes.
    """
    dropped: dict[str, int] = {}
    for path in map(Path, paths):
        if not path.exists():
            continue
        tmp = path.with_name(path.name + ".tmp")
        n = 0
        with path.open(encoding="utf-8") as src, tmp.open("w", encoding="utf-8") as dst:
            for line in src:
                try:
                    keep = json.loads(line)["full_name"] in done
                except (ValueError, KeyError, TypeError):
                    keep = False                  # partial last line
                if keep:
                    dst.write(line if line.endswith("\n") else line + "\n")
                elif line.strip():
                    n += 1
        tmp.replace(path)
        if n:
            dropped[path.name] = n
    return dropped


def main(argv: list[str] | None = None) -> int:
    global GIT_TIMEOUT
    ap = argparse.ArgumentParser(
        prog="sim_miner.corpus.measure",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--corpus", default=str(_D / "raw" / "candidates.jsonl"))
    ap.add_argument("--out", default=str(_D / "interim" / "files.jsonl"))
    ap.add_argument(
        "--repos-out",
        default=str(_D / "interim" / "repos.jsonl"),
        help="the repo-level table, joined on full_name",
    )
    ap.add_argument(
        "--commits-out",
        default=str(_D / "interim" / "repo_commits.jsonl"),
        help="one row per (repo, commit): the repo's state over time",
    )
    ap.add_argument(
        "--removals-out",
        default=str(_D / "interim" / "file_removals.jsonl"),
        help="one row per .py path deleted or renamed away, so a repo can be "
        "rebuilt as it stood at any commit",
    )
    ap.add_argument(
        "--merged-out",
        default=None,
        help="one row per commit a main-line merge brought in, with its own "
        "author, date and trailers, for criterion B6 (docs/09). Defaults to "
        "merged_commits.jsonl beside --commits-out",
    )
    ap.add_argument(
        "--at-head",
        action="store_true",
        help="read every file at HEAD instead of at its own commit. "
        "Faster and WRONG for any temporal question; the "
        "manifest records which mode produced each repo.",
    )
    ap.add_argument(
        "--manifest",
        default=str(_D / "external" / "corpus-manifest.jsonl"),
        help="the commit `sim manifest` pinned per repo; measured instead of "
        "HEAD. frame.py leaves commit_sha empty in candidates.jsonl, so "
        "without this every repo is measured at whatever HEAD its clone has.",
    )
    ap.add_argument("--workdir", default="../../_cache/sim-corpus")
    ap.add_argument("--repos", type=int, default=0, help="only the first N repos")
    ap.add_argument("--resume", action="store_true",
                    help="append, skipping repositories already measured")
    ap.add_argument("--timeout", type=int, default=GIT_TIMEOUT,
                    help="seconds one git call may take")
    args = ap.parse_args(argv)
    GIT_TIMEOUT = args.timeout
    # Beside the commit table it joins, so a run that names its outputs
    # never writes this one somewhere else.
    args.merged_out = args.merged_out or str(
        Path(args.commits_out).with_name("merged_commits.jsonl")
    )

    rows = [
        json.loads(l)
        for l in Path(args.corpus).read_text(encoding="utf-8").splitlines()
        if l.strip()
    ]
    if args.repos:
        rows = rows[: args.repos]
    workdir = Path(args.workdir).resolve()
    pins = {}
    if Path(args.manifest).exists():
        for line in Path(args.manifest).read_text(encoding="utf-8").splitlines():
            if line.strip():
                m = json.loads(line)
                pins[m["full_name"]] = m.get("commit_sha")

    # "w" truncates before the first repo is read, so an interrupted run
    # used to destroy the measurement it was replacing. --resume appends and
    # skips what is already there; a fresh run still starts clean.
    done = already_measured(Path(args.repos_out)) if args.resume else set()
    if args.resume:
        dropped = purge_incomplete(
            [args.out, args.commits_out, args.removals_out, args.merged_out, args.repos_out],
            done,
        )
        for table, n_dropped in dropped.items():
            print("  resuming: dropped %d half-written rows from %s" % (n_dropped, table))
    manifest_path = Path(args.out).with_suffix(".manifest.json")
    manifest = []
    if args.resume and manifest_path.exists():
        try:
            earlier = json.loads(manifest_path.read_text(encoding="utf-8"))
        except ValueError:
            earlier = {}
        manifest = [m for m in earlier.get("repos_done", []) if m.get("full_name") in done]
    n_candidates = len(rows)

    def save_manifest() -> None:
        # The whole table, not this invocation: on --resume the earlier
        # repos' entries were carried over above. Saved before every repo as
        # well as at the end, so a killed run still records how each finished
        # repo was read.
        manifest_path.write_text(
            json.dumps(
                {
                    "corpus": args.corpus,
                    "repos": n_candidates,
                    "file_rows": sum(m.get("file_rows", 0) for m in manifest),
                    "repos_done": manifest,
                },
                indent=1,
            )
            + "\n",
            encoding="utf-8",
        )

    if done:
        before = len(rows)
        rows = [r for r in rows if r["full_name"] not in done]
        print("  resuming: %d of %d already measured, %d to go"
              % (len(done), before, len(rows)))
    mode = "a" if args.resume else "w"
    out = Path(args.out).open(mode, encoding="utf-8")
    repos_out = Path(args.repos_out).open(mode, encoding="utf-8")
    commits_out = Path(args.commits_out).open(mode, encoding="utf-8")
    removals_out = Path(args.removals_out).open(mode, encoding="utf-8")
    merged_out = Path(args.merged_out).open(mode, encoding="utf-8")
    agent_config_paths = config_entries()
    total = 0
    total_merged = 0
    total_commits = 0
    for i, r in enumerate(rows, 1):
        save_manifest()
        name = r["full_name"]
        dest = workdir / name.replace("/", "__")
        try:
            sha = clone(name, dest, r.get("commit_sha") or pins.get(name))
        except Exception as e:  # noqa: BLE001
            print("  %2d/%d  %-34s CLONE FAILED %s" % (i, len(rows), name[:34], e))
            manifest.append({"full_name": name, "error": str(e)[:120]})
            continue

        try:
            # Backfilled before the history walks, not just before the reads
            # below: `log --numstat -M` and each `show <sha>:<manifest>` need
            # blob contents too, and on a blobless clone git fetches every
            # missing one as its own round trip. sabnzbd/sabnzbd's 8,988
            # commits ran past the 30-minute git timeout that way.
            if not args.at_head:
                backfilled = backfill(dest, git)
            timeline = build_timeline(floor_history(dest))
            chain = commit_chain(dest)
            # A file version and a commit take the floor of the first-parent
            # commit they belong to, found by when it landed (#34).
            landing = main_line_times(dest)

            def floor_of(sha_c):
                return floor_at(timeline, landing[sha_c]) if sha_c in landing else None

            tracked = set(py_files(dest))
            # Every .py path the walked history ever touched, not only those
            # still in the pinned tree. Measuring only survivors made any past
            # snapshot of a repo show the code that lived, not the code that
            # was there: sysidentpy added 176 .py files and deleted 17, and
            # those 17 had no rows at all. `in_pinned_tree` tells them apart.
            ever = {p for p in chain if p.endswith(".py")} | tracked

            # ---- every (commit, path) this repo needs, read AT that commit ---
            # One cat-file process for the whole repo, after a one-off blob
            # backfill. Measured on this corpus: `git show` per row is 225 ms on
            # a blobless clone and batching alone does not help, because each
            # missing blob is its own network round trip. Backfilled first, the
            # same batched read is 0.1 ms -- about 2000x, and the difference
            # between a 60-minute run and a 1-second one. The backfill is at
            # the top of this block. Read READ_BATCH versions at a time, so
            # memory holds one batch of contents rather than the history.
            # Paths the walked window never touched have no versions to read.
            todo = [rel for rel in sorted(ever) if chain.get(rel)]
            groups = batches(todo, chain, READ_BATCH)
            loaded: set[str] = set()

            n = 0
            missing = 0
            mine: list[dict] = []  # this repo's rows, for its profile
            head_text: dict[str, str] = {}
            for rel in todo:
                if rel not in loaded:
                    group = next(groups)
                    loaded = set(group)
                    wanted = [(sha_c, p) for p in group
                              for sha_c, _when, churn_c in chain[p]
                              if churn_c.get("change_kind") != "D"]
                    blobs = {} if args.at_head else read_many(dest, wanted)
                entries = chain[rel]
                # The chain is newest-first, so the LAST entry is the file's
                # first appearance in the walked window and `ordinal` counts
                # forward from it.
                born = entries[-1][1]
                n_entries = len(entries)
                for pos, (sha_c, when, churn) in enumerate(entries):
                    if churn.get("change_kind") == "D":
                        continue  # no content: recorded in file_removals
                    content = blobs.get((sha_c, rel))
                    if content is None:
                        if not args.at_head:
                            # The path did not exist at that commit -- renamed in,
                            # or the commit touched it via a rename git log
                            # --follow reported. Skipped, and counted, rather
                            # than silently backfilled with today's bytes.
                            missing += 1
                            continue
                        # Through cat-file, not the working tree: the clone is
                        # --no-checkout, so there is no file on disk to read.
                        if rel not in head_text:
                            got = read_many(dest, [("HEAD", rel)])
                            head_text[rel] = got.get(("HEAD", rel), "")
                        content = head_text[rel]
                    row = build_file_row(
                        full_name=name,
                        commit_sha=sha_c,
                        author_date=when,
                        file_path=rel,
                        content=content,
                        floor_at_commit=floor_of(sha_c),
                        first_seen=born,
                        ordinal=n_entries - 1 - pos,
                        churn=churn,
                    )
                    row["in_pinned_tree"] = rel in tracked
                    mine.append(row)
                    n += 1

            # ---- one row per (repo, commit) ---------------------------------
            # The moment-addressable grain. Floors are resolved point-in-time,
            # once per distinct commit rather than once per row.
            # One `git log --raw --numstat` pass gives identity, timing, the
            # message and the churn for EVERY commit -- not only the ones that
            # touched Python, because the running totals cannot be accumulated
            # over a history with gaps in it.
            log_rows = parse_commit_log(git(dest, "log", *LOG_ARGS))
            crows = build_commit_rows(
                name, mine, floor_of, sha, log_rows
            )

            # ---- the repo-level row, from the same pass ---------------------
            # Built here because this is the only place holding BOTH the
            # candidate metadata and the floor timeline. The timeline is
            # otherwise discarded once per-commit floors have been resolved.
            dates = sorted(x["author_date"] for x in mine) or [None]
            repo_row = build_repo_row(
                candidate=r,
                # The pinned tree only: a profile collapses rows to each path's
                # latest version, and a deleted file's would count as present.
                profile=repo_profiles(
                    [x for x in mine if x["in_pinned_tree"]]
                ).get(name, {}),
                timeline=timeline,
                pinned_sha=sha,
                observed=(dates[0], dates[-1]),
                history=history_summary(crows, len(tracked)),
            )
            # Who wrote what landed through each merge (criterion B6). Only
            # commit fields and file names are read, so this adds no blobs.
            merged = collect_merged(dest, name, git)
            repo_row["merged_commits"] = len(merged)
            repo_row.update(first_agent_config(dest, git, agent_config_paths))

            # Written only once the repo is fully measured: files and commits
            # first, the repo row last, each flushed. A repo row on disk thus
            # means its other rows are complete, which is what --resume and
            # purge_incomplete rely on. Unflushed, the repo rows of four
            # finished repos were lost when the 22 Oct run was killed.
            out.writelines(json.dumps(x) + "\n" for x in mine)
            commits_out.writelines(json.dumps(x) + "\n" for x in crows)
            gone = removals(name, chain)
            removals_out.writelines(json.dumps(x) + "\n" for x in gone)
            merged_out.writelines(json.dumps(x) + "\n" for x in merged)
            out.flush()
            commits_out.flush()
            removals_out.flush()
            merged_out.flush()
            repos_out.write(json.dumps(repo_row) + "\n")
            repos_out.flush()
            total += n
            total_commits += len(crows)
            total_merged += len(merged)

            manifest.append(
                {
                    "full_name": name,
                    "head_sha": sha,
                    "file_rows": n,
                    "commit_rows": len(crows),
                    "merged_rows": len(merged),
                    "files": len(tracked),
                    "files_ever": len(ever),
                    "removals": len(gone),
                    "floor_periods": len(timeline),
                    "blobs_missing_at_commit": missing,
                    "content_read_at": "head" if args.at_head else "commit",
                }
            )
            print(
                "  %2d/%d  %-28s %s %5d rows %5d commits %3d floors %s"
                % (
                    i,
                    len(rows),
                    name[:28],
                    sha[:8],
                    n,
                    len(crows),
                    len(timeline),
                    ("(%d absent)" % missing) if missing else "",
                ),
                flush=True,
            )

        except Exception as e:  # noqa: BLE001
            # One repository must not end a run that takes hours. Its rows
            # are written only once it is fully measured, so nothing of it
            # reached the tables and a later --resume measures it again.
            err = "%s: %s" % (type(e).__name__, e)
            print("  %2d/%d  %-34s FAILED %s" % (i, len(rows), name[:34], err[:120]),
                  flush=True)
            manifest.append({"full_name": name, "error": err[:200]})
    out.close()
    repos_out.close()
    commits_out.close()
    removals_out.close()
    merged_out.close()
    save_manifest()
    print("\n  wrote %-20s %7d rows   one per repo" % (args.repos_out, len(manifest)))
    print(
        "  wrote %-20s %7d rows   one per (repo, commit)"
        % (args.commits_out, total_commits)
    )
    print("  wrote %-20s %7d rows   one per (file, commit)" % (args.out, total))
    print(
        "  wrote %-20s %7d rows   one per commit a merge brought in"
        % (args.merged_out, total_merged)
    )
    print("  joined on full_name, and on (full_name, commit_sha) for a moment")
    print(
        "  content read at: %s"
        % ("HEAD -- NOT temporal" if args.at_head else "each row's own commit")
    )
    print("  joined on full_name")
    return 0


if __name__ == "__main__":
    sys.exit(main())
