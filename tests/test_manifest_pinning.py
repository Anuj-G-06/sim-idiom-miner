"""Pinning the frame to commit SHAs, so a corpus can be shared and re-fetched.

`docs/01-literature.md` §7 item 5 pre-registers: "Pin every repository to a
commit SHA; record URL, SHA, path, line span and author date." The frame does
not do it. `frame.py` writes `"commit_sha": None,  # pinned at acquire time`,
and acquire has run once, over one repository.

That gap is not cosmetic. An unpinned list is a list of NAMES, not a corpus:
clone it tomorrow and you get different code, so two people measuring the same
"corpus" measure different things and neither can tell. A detector accuracy
figure computed against an unpinned corpus cannot be reproduced or defended.

A manifest is a REFERENCE, never a copy. Resolving one fetches code from the
project that published it, under that project's terms, which is what keeps the
benchmark free of any mined licence.
"""
import json
import sys
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sim_miner.corpus.manifest import MANIFEST_COLUMNS, build


def _cand(name, stars=600, branch="main", license_="MIT"):
    return {"full_name": name, "repo_url": "https://github.com/" + name,
            "default_branch": branch, "stars": stars, "license": license_,
            "snapshot_date": "2026-10-05T22:50:52+00:00",
            "funnel_stage_admitted": "gates", "commit_sha": None}


# ------------------------------------------------------------------ pinning
def test_a_resolved_sha_is_written_onto_the_row():
    rows = build([_cand("a/b")], lambda full_name, branch: "a" * 40)
    assert rows[0]["commit_sha"] == "a" * 40


def test_the_branch_is_passed_to_the_resolver():
    # Resolving the wrong branch pins the wrong history. The candidate row
    # already records default_branch and several are "master", not "main".
    seen = []
    build([_cand("a/b", branch="master")],
          lambda full_name, branch: seen.append((full_name, branch)) or "f" * 40)
    assert seen == [("a/b", "master")]


def test_a_repo_that_cannot_be_resolved_is_kept_with_a_null_sha():
    # NOT dropped. Dropping silently would break the funnel accounting in
    # funnel.json, which is the one artefact that explains why 440 became 142.
    # A consumer that needs reproducibility filters on commit_sha itself.
    rows = build([_cand("gone/away")], lambda full_name, branch: None)
    assert len(rows) == 1
    assert rows[0]["commit_sha"] is None


def test_every_row_has_exactly_the_declared_columns():
    rows = build([_cand("a/b")], lambda full_name, branch: "c" * 40)
    assert tuple(rows[0]) == MANIFEST_COLUMNS


def test_the_manifest_carries_no_source_code():
    # The whole reference-not-copy design rests on this. A column holding file
    # content would propagate the mined project's licence into our repo.
    rows = build([_cand("a/b")], lambda full_name, branch: "d" * 40)
    blob = json.dumps(rows)
    for forbidden in ("content", "source", "text", "body", "code"):
        assert forbidden not in rows[0], forbidden
    assert len(blob) < 2000          # references are small; copies are not
