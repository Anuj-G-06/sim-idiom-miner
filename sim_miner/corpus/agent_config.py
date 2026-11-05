"""When a repository first added an agent config file (criterion B6, docs/09).

CLAUDE.md, .cursor/, AGENTS.md and the rest of Robbes et al.'s file column
mark a repository as using AI tools from that date. They never label a
commit: a team that adds CLAUDE.md still writes code by hand. A missing file
means nothing either, since about 20% of projects with agent configuration
keep all of it out of git (Robbes et al. 2026, section 5.2).

Paths are read from the repository root, so a docs/agent.md in a library
about agents does not count. Mining does not classify: this records the
first such file, its commit and its author date, and nothing else.
"""

from __future__ import annotations

import datetime as dt

import yaml

from .. import paths

_NUL, _START = "\x00", "\x02"
EMPTY = {
    "ai_config_first_added_sha": None,
    "ai_config_first_added_date": None,
    "ai_config_first_added_path": None,
}


def config_entries(criterion=None) -> list[str]:
    """The config paths of the criterion's `ai:` block."""
    with open(criterion or paths.CRITERION, encoding="utf-8") as fh:
        return list(yaml.safe_load(fh)["ai"]["config_files"])


def pathspecs(entries: list[str]) -> list[str]:
    """Root-anchored git pathspecs: a trailing / is a directory, * a glob."""
    return [":(glob)" + (e + "**" if e.endswith("/") else e) for e in entries]


def first_agent_config(repo, git, entries: list[str]) -> dict:
    """The earliest commit, by author date, that added a config path.

    Every commit reachable from HEAD is searched, not only the main line: a
    file added on a branch dates from that branch commit. Only file names are
    read, so this runs on a clone made without file contents.
    """
    raw = git(
        repo,
        "log",
        "--diff-filter=A",
        "--no-renames",
        "--name-only",
        "--format=%x02%H%x00%at",
        "HEAD",
        "--",
        *pathspecs(entries),
    )
    best = None
    for chunk in raw.split(_START)[1:]:
        head, _, names = chunk.partition("\n")
        sha, at = head.strip().split(_NUL)
        added = sorted(n for n in names.splitlines() if n.strip())
        if added and (best is None or int(at) < best[1]):
            best = (sha, int(at), added[0])
    if best is None:
        return dict(EMPTY)
    return {
        "ai_config_first_added_sha": best[0],
        "ai_config_first_added_date": dt.datetime.fromtimestamp(best[1], dt.timezone.utc)
        .date()
        .isoformat(),
        "ai_config_first_added_path": best[2],
    }
