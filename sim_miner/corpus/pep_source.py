"""The PEP registry, read from the official `python/peps` repository.

Why the repo rather than peps.python.org:

  stable contract   the rendered HTML changed twice during a single working
                    session (a colon moved inside a <span>, a second <h1>
                    appeared). The .rst headers are RFC-822 and have been
                    stable for twenty years.
  provenance        it is git. The registry pins to a SHA, so a published
                    number can be traced to the exact PEP text behind it.
  evolving          `git pull` advances the benchmark. A new PEP is a new file,
                    not a re-scrape; a status change is a diff.
  history           `git log` over one PEP gives its own timeline - when it was
                    created, accepted, superseded. Crossref serves none of that.

Every PEP is `peps/pep-NNNN.rst`, opening with an RFC-822 header block
terminated by the first blank line.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

UPSTREAM = "https://github.com/python/peps.git"
PEP_FILE = re.compile(r"^pep-(\d{4})\.rst$")
_HEADER = re.compile(r"^([A-Za-z][A-Za-z0-9-]*):\s*(.*)$")


def parse_pep_headers(source: str) -> dict[str, str]:
    """RFC-822 header block, up to the first blank line.

    Continuation lines (indented) fold into the preceding value, which is how
    multi-author PEPs wrap.
    """
    out: dict[str, str] = {}
    last: str | None = None
    for line in source.splitlines():
        if not line.strip():
            break
        if line[:1].isspace() and last:
            out[last] = (out[last] + " " + line.strip()).strip()
            continue
        m = _HEADER.match(line)
        if not m:
            break
        last = m.group(1)
        out[last] = m.group(2).strip()
    return out


def clone_or_update(dest: Path, *, pin: str | None = None) -> str:
    """Make `dest` a checkout of python/peps and return the SHA it is pinned to.

    Blobless: we need every .rst eventually, but not the full history of each,
    and the repo is ~48 MB.
    """
    if not (dest / ".git").exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["git", "clone", "--filter=blob:none", UPSTREAM, str(dest)],
            check=True,
            capture_output=True,
            text=True,
        )
    else:
        subprocess.run(
            ["git", "-C", str(dest), "fetch", "--quiet", "origin"],
            check=True,
            capture_output=True,
            text=True,
        )
    if pin:
        subprocess.run(
            ["git", "-C", str(dest), "checkout", "--quiet", pin],
            check=True,
            capture_output=True,
            text=True,
        )
    sha = subprocess.run(
        ["git", "-C", str(dest), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    return sha


def read_all(checkout: Path) -> dict[int, dict[str, str]]:
    """Every PEP's headers, keyed by number."""
    out: dict[int, dict[str, str]] = {}
    for p in sorted((checkout / "peps").glob("pep-*.rst")):
        m = PEP_FILE.match(p.name)
        if not m:
            continue
        out[int(m.group(1))] = parse_pep_headers(
            p.read_text(encoding="utf-8", errors="replace")
        )
    return out


def pep_history(checkout: Path, number: int) -> list[tuple[str, str, str]]:
    """(iso_date, sha, subject) for every commit touching this PEP.

    This is where acceptance and status-change dates come from. The Resolution
    header is usually a mailing-list link rather than a date, and Crossref
    serves no abstract for these at all, so the file's own history is the only
    machine-readable record.
    """
    rel = "peps/pep-%04d.rst" % number
    p = subprocess.run(
        [
            "git",
            "-C",
            str(checkout),
            "log",
            "--follow",
            "--format=%aI%x09%H%x09%s",
            "--",
            rel,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    rows = []
    for line in (p.stdout or "").splitlines():
        parts = line.split("\t")
        if len(parts) == 3:
            rows.append((parts[0][:10], parts[1], parts[2]))
    return rows
