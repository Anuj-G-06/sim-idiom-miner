"""Reading file contents AT a past commit, in bulk.

Everything in this study is time-dependent -- that is what makes the
benchmark evolving -- so a row that says "this file, at this commit" has to
carry the file as it was AT that commit. Until this module existed, every
row carried content read at HEAD: the commit and date were right, and the
interpreter floor resolved correctly, but `loc`, `sloc`, `ast_nodes` and
`content_sha256` all described today's file. The temporal columns were real
and the measurements were not.

Doing it naively is unaffordable. Measured on this corpus:

    git show <sha>:<path>, blobless clone      225 ms/read   61 min
    cat-file --batch, blobless clone           237 ms/read   64 min
    cat-file --batch, blobs backfilled           0.1 ms/read   ~1 s

The middle row is the surprising one: batching alone buys nothing, because
in a partial clone each missing blob is its own network round trip and git
does not coalesce lazy fetches within a batch session. Both changes are
needed, and together they are a ~2000x difference:

  1. backfill(repo)   -- one fetch per repo, ~3 s and ~20 MB
  2. read_many(...)   -- one cat-file process per repo
"""

from __future__ import annotations

import subprocess
from pathlib import Path


def parse_batch(raw: bytes, requests: list[str]) -> dict[str, str]:
    """Parse `git cat-file --batch` output, pairing records with requests.

    The stream is binary and CANNOT be split on newlines: a blob's own bytes
    may contain anything, including something that looks exactly like a
    record header. The declared length is the only safe delimiter.

        <oid> <type> <size>\\n<size bytes>\\n      found
        <request> missing\\n                      not found

    Missing records still consume one request, so the pairing has to advance
    through them -- a file is added partway through a repo's history, so most
    (file, commit) pairs for early commits simply do not exist.
    """
    out: dict[str, str] = {}
    pos = 0
    n = len(raw)
    for req in requests:
        if pos >= n:
            break
        nl = raw.find(b"\n", pos)
        if nl == -1:
            break
        header = raw[pos:nl]
        pos = nl + 1
        parts = header.split(b" ")
        if len(parts) < 3:
            continue  # "<request> missing" -- nothing to skip
        kind, size_s = parts[-2], parts[-1]
        try:
            size = int(size_s)
        except ValueError:
            continue
        body = raw[pos : pos + size]
        pos += size + 1  # +1 for the trailing newline
        if kind == b"blob":
            out[req] = body.decode("utf-8", "replace")
        # a tree or commit object is not a file; consumed, not returned
    return out


def backfill(repo: Path, git) -> bool:
    """Download the blobs a partial clone deferred. Idempotent.

    `fetch --refetch` alone does nothing here: it honours the filter stored
    in the remote config, so it re-fetches with the same blob:none and the
    repository grows by zero bytes. The filter has to come off first.

    With the filter off, a refetch cut short leaves a clone that looks full,
    so `sim.backfill` is set before it comes off and unset only once the
    refetch has finished; while it is set, the next call fetches again.
    """
    def get(key: str) -> str:
        try:
            return git(repo, "config", "--get", key).strip()
        except RuntimeError:
            return ""

    current = get("remote.origin.partialclonefilter")
    if not current and get("sim.backfill") != "pending":
        return False  # already a full clone
    try:
        if current:
            git(repo, "config", "sim.backfill", "pending")
            git(repo, "config", "--unset", "remote.origin.partialclonefilter")
        git(repo, "fetch", "--refetch", "--quiet", "origin", timeout=3600)
        git(repo, "config", "--unset", "sim.backfill")
    except RuntimeError:
        return False
    return True


def read_many(repo: Path, pairs: list[tuple[str, str]]) -> dict[tuple[str, str], str]:
    """Contents of many (commit_sha, path) pairs, through one git process.

    Pairs whose path did not exist at that commit are absent from the result
    rather than present-and-empty, because an empty file is a real state and
    has to stay distinguishable from a missing one.
    """
    if not pairs:
        return {}
    requests = ["%s:%s" % (sha, path) for sha, path in pairs]
    p = subprocess.run(
        ["git", "-C", str(repo), "cat-file", "--batch"],
        input=("\n".join(requests) + "\n").encode("utf-8"),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=3600,
    )
    found = parse_batch(p.stdout, requests)
    return {pairs[i]: found[r] for i, r in enumerate(requests) if r in found}
